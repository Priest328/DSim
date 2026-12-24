#include "DSimSynchronizedQCore.h"

#include "HAL/PlatformTime.h"
#include "ProfilingDebugging/CpuProfilerTrace.h"

int32 FDSimSynchronizedQCore::ActionSlot(EBotAction Action)
{
	const int32 Slot = static_cast<int32>(Action) - 1;
	return Slot >= 0 && Slot < 3 ? Slot : INDEX_NONE;
}

float FDSimSynchronizedQCore::TerminalReward(EDSimEpisodeFinishReason Reason)
{
	switch (Reason)
	{
	case EDSimEpisodeFinishReason::GoalReached: return 1.0f;
	case EDSimEpisodeFinishReason::BotKilledByDrone: return -1.0f;
	case EDSimEpisodeFinishReason::DroneCrashed: return 0.4f;
	case EDSimEpisodeFinishReason::Timeout: return -0.2f;
	default: return 0.0f;
	}
}

bool FDSimSynchronizedQCore::Configure(const TArray<int32>& PairIndices, int32 InInterval, float InAlpha, float InGamma, float InInitialQ)
{
	if (PairIndices.IsEmpty() || InInterval <= 0 || !FMath::IsFinite(InAlpha) || InAlpha <= 0.0f || InAlpha > 1.0f ||
		!FMath::IsFinite(InGamma) || InGamma < 0.0f || InGamma > 1.0f || !FMath::IsFinite(InInitialQ)) return false;
	TSet<int32> Unique;
	for (int32 Pair : PairIndices)
	{
		if (Pair < 0 || Unique.Contains(Pair)) return false;
		Unique.Add(Pair);
	}
	Collectors.Reset(); GlobalQ.Reset(); LastCommittedBatch.Reset();
	bEpisodeBarrier = false;
	Interval = InInterval; Alpha = InAlpha; Gamma = InGamma; InitialQ = InInitialQ;
	PolicyVersion = 0; AppliedTransitions = 0; BarrierCount = 0; BarrierSeconds = 0.0;
	for (int32 Pair : PairIndices)
	{
		FDSimSyncQCollector& Collector = Collectors.Add(Pair);
		Collector.PairIndex = Pair;
	}
	return true;
}

bool FDSimSynchronizedQCore::ConfigureEpisodes(const TArray<int32>& PairIndices, int32 InInterval, float InAlpha, float InGamma, float InInitialQ)
{
	if (!Configure(PairIndices, InInterval, InAlpha, InGamma, InInitialQ)) return false;
	bEpisodeBarrier = true;
	return true;
}

bool FDSimSynchronizedQCore::StateFromObservation(const FDSimObservation& Observation, int32& OutState, int32 StateVersion)
{
	if (StateVersion < 1 || StateVersion > 5) return false;
	if ((Observation.SchemaVersion != 1 && Observation.SchemaVersion != 2) ||
		Observation.Values.Num() != (Observation.SchemaVersion == 2 ? 13 : 7)) return false;
	for (float Value : Observation.Values) if (!FMath::IsFinite(Value)) return false;
	if (StateVersion >= 3)
	{
		if (Observation.SchemaVersion != 2) return false;
		// Variants B/C/D retain v1's 100 cm rounding, with an explicit bounded
		// positional domain so every packed 32-bit key is collision-free.
		const int32 XBin = FMath::RoundToInt(Observation.Values[0] * 100.0f);
		const int32 YBin = FMath::RoundToInt(Observation.Values[1] * 100.0f);
		if (XBin < -128 || XBin > 127 || YBin < -128 || YBin > 127) return false;
		const uint32 CoverAvailable = Observation.Values[10] > 0.5f ? 1u : 0u;
		uint32 Packed = ((((static_cast<uint32>(XBin + 128) << 8) |
			static_cast<uint32>(YBin + 128)) << 1) | CoverAvailable);
		if (StateVersion == 3 || StateVersion == 5)
			Packed = (Packed << 1) | (Observation.Values[12] > 0.5f ? 1u : 0u);
		if (StateVersion == 4 || StateVersion == 5)
		{
			const float GoalX = Observation.Values[0], GoalY = Observation.Values[1];
			const float DroneX = Observation.Values[2], DroneY = Observation.Values[3];
			const float DroneDistanceCm = FVector2D(DroneX, DroneY).Size() * 10000.0f;
			uint32 DroneDistanceBin = 0;
			if (Observation.Values[6] > 0.5f)
			{
				const float Thresholds[] = {500.f, 1000.f, 2000.f, 3000.f, 5000.f, 8000.f};
				DroneDistanceBin = 7;
				for (int32 Index = 0; Index < UE_ARRAY_COUNT(Thresholds); ++Index)
					if (DroneDistanceCm < Thresholds[Index]) { DroneDistanceBin = Index + 1; break; }
			}
			auto Sector = [](float Y, float X) -> int32
			{
				const float Angle = FMath::Atan2(Y, X) + PI;
				return FMath::Clamp(FMath::FloorToInt(Angle * (8.0f / (2.0f * PI))), 0, 7);
			};
			const int32 GoalSector = Sector(GoalY, GoalX);
			const int32 DroneSector = Observation.Values[6] > 0.5f ? Sector(DroneY, DroneX) : GoalSector;
			const uint32 RelativeDroneSector = static_cast<uint32>((DroneSector - GoalSector + 8) % 8);
			Packed = (Packed << 6) | (DroneDistanceBin << 3) | RelativeDroneSector;
		}
		OutState = static_cast<int32>(Packed);
		return true;
	}
	if (StateVersion == 2)
	{
		if (Observation.SchemaVersion != 2) return false;
		const float GoalX = Observation.Values[0], GoalY = Observation.Values[1];
		const float DroneX = Observation.Values[2], DroneY = Observation.Values[3];
		const float GoalDistanceCm = FVector2D(GoalX, GoalY).Size() * 10000.0f;
		const float DroneDistanceCm = FVector2D(DroneX, DroneY).Size() * 10000.0f;
		const int32 GoalDistanceBin = FMath::Clamp(FMath::FloorToInt(GoalDistanceCm / 2000.0f), 0, 7);
		int32 DroneDistanceBin = 0;
		if (Observation.Values[6] > 0.5f)
		{
			const float Thresholds[] = {500.f, 1000.f, 2000.f, 3000.f, 5000.f, 8000.f};
			DroneDistanceBin = 7;
			for (int32 Index = 0; Index < UE_ARRAY_COUNT(Thresholds); ++Index)
				if (DroneDistanceCm < Thresholds[Index]) { DroneDistanceBin = Index + 1; break; }
		}
		auto Sector = [](float Y, float X) -> int32
		{
			const float Angle = FMath::Atan2(Y, X) + PI;
			return FMath::Clamp(FMath::FloorToInt(Angle * (8.0f / (2.0f * PI))), 0, 7);
		};
		const int32 GoalSector = Sector(GoalY, GoalX);
		const int32 DroneSector = Observation.Values[6] > 0.5f ? Sector(DroneY, DroneX) : GoalSector;
		const int32 RelativeDroneSector = (DroneSector - GoalSector + 8) % 8;
		const int32 CoverAvailable = Observation.Values[10] > 0.5f ? 1 : 0;
		const int32 CoverBetween = Observation.Values[12] > 0.5f ? 1 : 0;
		OutState = (((((GoalDistanceBin * 8 + GoalSector) * 8 + DroneDistanceBin) * 8 +
			RelativeDroneSector) * 2 + CoverAvailable) * 2 + CoverBetween);
		return true;
	}
	// 100 cm bins of the relative goal vector. Cover availability is an observable bit.
	const int32 X = FMath::Clamp(FMath::RoundToInt(Observation.Values[0] * 100.0f), -16384, 16383) + 16384;
	const int32 Y = FMath::Clamp(FMath::RoundToInt(Observation.Values[1] * 100.0f), -16384, 16383) + 16384;
	const uint32 Cover = Observation.SchemaVersion == 2 && Observation.Values[10] > 0.5f ? 1u : 0u;
	OutState = static_cast<int32>((static_cast<uint32>(X) << 16) | (static_cast<uint32>(Y) << 1) | Cover);
	return true;
}

bool FDSimSynchronizedQCore::SelectAction(int32 PairIndex, int32 State, float Epsilon, FRandomStream& Random, EBotAction& OutAction) const
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_SelectAction);
	if (!Collectors.Contains(PairIndex) || IsBlocked(PairIndex) || !FMath::IsFinite(Epsilon) || Epsilon < 0.0f || Epsilon > 1.0f) return false;
	if (Random.FRand() < Epsilon)
	{
		OutAction = static_cast<EBotAction>(Random.RandRange(1, 3));
		return true;
	}
	OutAction = EBotAction::TowardGoal;
	float Best = GetPolicyQ(PairIndex, State, OutAction);
	for (EBotAction Action : {EBotAction::TowardCover, EBotAction::RandomMove})
	{
		const float Candidate = GetPolicyQ(PairIndex, State, Action);
		if (Candidate > Best) { Best = Candidate; OutAction = Action; }
	}
	return true;
}

bool FDSimSynchronizedQCore::InstallTable(const TMap<int32, TArray<float>>& Table, int32 Version, int64 UpdateCount)
{
	if (Collectors.IsEmpty() || Version < 0 || UpdateCount < 0 || !GlobalQ.IsEmpty() || AppliedTransitions != 0) return false;
	for (const auto& Entry : Table)
	{
		if (Entry.Value.Num() != 3) return false;
		for (float Value : Entry.Value) if (!FMath::IsFinite(Value)) return false;
	}
	GlobalQ = Table;
	PolicyVersion = Version;
	AppliedTransitions = UpdateCount;
	for (auto& Entry : Collectors)
	{
		Entry.Value.PolicySnapshot = GlobalQ;
		Entry.Value.PolicyVersion = Version;
	}
	return true;
}

bool FDSimSynchronizedQCore::Record(const FDSimSyncQTransition& Transition, double NowSeconds)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_Record);
	FDSimSyncQCollector* Collector = Collectors.Find(Transition.PairIndex);
	if (!Collector || Collector->bFinished || IsBlocked(Transition.PairIndex) ||
		Transition.EpisodeId <= 0 || Transition.StepIndex < 0 || ActionSlot(Transition.Action) == INDEX_NONE ||
		!FMath::IsFinite(Transition.Reward) || !FMath::IsFinite(NowSeconds) ||
		Transition.EpisodeId < Collector->LastEpisode ||
		(Transition.EpisodeId == Collector->LastEpisode && Transition.StepIndex <= Collector->LastStep) ||
		(Transition.EpisodeId == Collector->LastEpisode && Collector->bLastTerminal) ||
		(Collector->LastEpisode > 0 && Transition.EpisodeId > Collector->LastEpisode && !Collector->bLastTerminal) ||
		(Collector->LastEpisode > 0 && Transition.EpisodeId > Collector->LastEpisode + 1)) return false;
	Collector->Buffer.Add(Transition);
	Collector->LastEpisode = Transition.EpisodeId;
	Collector->LastStep = Transition.StepIndex;
	Collector->bLastTerminal = Transition.bTerminal;
	++Collector->ExecutedActions;
	if (!bEpisodeBarrier && Collector->Buffer.Num() == Interval) Collector->WaitingSince = NowSeconds;
	return true;
}

bool FDSimSynchronizedQCore::CompleteEpisode(int32 PairIndex, int32 EpisodeId, double NowSeconds)
{
	FDSimSyncQCollector* Collector = Collectors.Find(PairIndex);
	if (!Collector || Collector->bFinished || !FMath::IsFinite(NowSeconds) ||
		EpisodeId != Collector->CompletedEpisodes + 1 ||
		(Collector->LastEpisode != EpisodeId && Collector->LastEpisode != EpisodeId - 1)) return false;
	Collector->CompletedEpisodes = EpisodeId;
	Collector->LastEpisode = EpisodeId;
	Collector->bLastTerminal = true;
	if (bEpisodeBarrier && Collector->CompletedEpisodes - Collector->EpisodesAtBarrier == Interval)
		Collector->WaitingSince = NowSeconds;
	return true;
}

bool FDSimSynchronizedQCore::SetSimulationSeconds(int32 PairIndex, double Seconds)
{
	FDSimSyncQCollector* Collector = Collectors.Find(PairIndex);
	if (!Collector || !FMath::IsFinite(Seconds) || Seconds < Collector->SimulationSeconds) return false;
	Collector->SimulationSeconds = Seconds;
	return true;
}

bool FDSimSynchronizedQCore::FinishCollector(int32 PairIndex, double NowSeconds)
{
	FDSimSyncQCollector* Collector = Collectors.Find(PairIndex);
	if (!Collector || Collector->bFinished || !FMath::IsFinite(NowSeconds)) return false;
	Collector->bFinished = true;
	if (Collector->Buffer.Num() > 0 && Collector->WaitingSince == 0.0) Collector->WaitingSince = NowSeconds;
	return true;
}

bool FDSimSynchronizedQCore::IsBlocked(int32 PairIndex) const
{
	const FDSimSyncQCollector* Collector = Collectors.Find(PairIndex);
	return !Collector || Collector->bFinished || (bEpisodeBarrier
		? Collector->CompletedEpisodes - Collector->EpisodesAtBarrier >= Interval
		: Collector->Buffer.Num() >= Interval);
}

bool FDSimSynchronizedQCore::CanSynchronize() const
{
	if (Collectors.IsEmpty() || Interval <= 0) return false;
	bool bAnyBuffered = false;
	bool bAnyEpisodeProgress = false;
	for (const auto& Entry : Collectors)
	{
		const FDSimSyncQCollector& Collector = Entry.Value;
		bAnyBuffered |= !Collector.Buffer.IsEmpty();
		bAnyEpisodeProgress |= Collector.CompletedEpisodes > Collector.EpisodesAtBarrier;
		if (!Collector.bFinished && !IsBlocked(Entry.Key)) return false;
	}
	return bAnyBuffered || (bEpisodeBarrier && bAnyEpisodeProgress);
}

float FDSimSynchronizedQCore::ReadQ(const TMap<int32, TArray<float>>& Table, int32 State, EBotAction Action) const
{
	const int32 Slot = ActionSlot(Action);
	const TArray<float>* Values = Table.Find(State);
	return Slot != INDEX_NONE && Values && Values->IsValidIndex(Slot) ? (*Values)[Slot] : InitialQ;
}

TArray<float>& FDSimSynchronizedQCore::EnsureState(int32 State)
{
	TArray<float>& Values = GlobalQ.FindOrAdd(State);
	if (Values.IsEmpty()) Values.Init(InitialQ, 3);
	return Values;
}

float FDSimSynchronizedQCore::GetPolicyQ(int32 PairIndex, int32 State, EBotAction Action) const
{
	const FDSimSyncQCollector* Collector = Collectors.Find(PairIndex);
	return Collector ? ReadQ(Collector->PolicySnapshot, State, Action) : InitialQ;
}

float FDSimSynchronizedQCore::GetGlobalQ(int32 State, EBotAction Action) const
{
	return ReadQ(GlobalQ, State, Action);
}

bool FDSimSynchronizedQCore::Synchronize(double NowSeconds)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_Synchronize);
	if (!CanSynchronize() || !FMath::IsFinite(NowSeconds)) return false;
	const double Started = FPlatformTime::Seconds();
	TArray<FDSimSyncQTransition> Batch;
	for (auto& Entry : Collectors) Batch.Append(Entry.Value.Buffer);
	// This total order does not depend on callback or TMap iteration order.
	Batch.Sort([](const FDSimSyncQTransition& A, const FDSimSyncQTransition& B)
	{
		if (A.EpisodeId != B.EpisodeId) return A.EpisodeId < B.EpisodeId;
		if (A.StepIndex != B.StepIndex) return A.StepIndex < B.StepIndex;
		return A.PairIndex < B.PairIndex;
	});
	{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_ApplyUpdates);
	for (const FDSimSyncQTransition& T : Batch)
	{
		const float OldQ = GetGlobalQ(T.State, T.Action);
		float NextMax = 0.0f;
		if (!T.bTerminal)
		{
			NextMax = GetGlobalQ(T.NextState, EBotAction::TowardGoal);
			NextMax = FMath::Max(NextMax, GetGlobalQ(T.NextState, EBotAction::TowardCover));
			NextMax = FMath::Max(NextMax, GetGlobalQ(T.NextState, EBotAction::RandomMove));
		}
		EnsureState(T.State)[ActionSlot(T.Action)] = OldQ + Alpha * (T.Reward + Gamma * NextMax - OldQ);
		++AppliedTransitions;
		++Collectors.FindChecked(T.PairIndex).CommittedUpdates;
	}
	}
	LastCommittedBatch = Batch;
	++PolicyVersion; ++BarrierCount;
	{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_PublishPolicy);
	for (auto& Entry : Collectors)
	{
		FDSimSyncQCollector& Collector = Entry.Value;
		if (Collector.WaitingSince > 0.0) Collector.TotalWaitSeconds += FMath::Max(0.0, NowSeconds - Collector.WaitingSince);
		Collector.WaitingSince = 0.0;
		Collector.Buffer.Reset();
		Collector.EpisodesAtBarrier = Collector.CompletedEpisodes;
		Collector.PolicySnapshot = GlobalQ;
		Collector.PolicyVersion = PolicyVersion;
	}
	}
	BarrierSeconds += FPlatformTime::Seconds() - Started;
	return true;
}
