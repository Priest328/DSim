#pragma once

#include "CoreMinimal.h"
#include "DSim/AI/Training/DSimAgentTypes.h"
#include "DSim/AI/Training/DSimTrainingTypes.h"

/** An executed, validated transition. State keys are supplied by one shared discretizer. */
struct FDSimSyncQTransition
{
	int32 PairIndex = INDEX_NONE;
	int32 EpisodeId = 0;
	int32 StepIndex = 0;
	int32 State = 0;
	EBotAction Action = EBotAction::None;
	float Reward = 0.0f;
	int32 NextState = 0;
	bool bTerminal = false;
};

struct FDSimSyncQCollector
{
	int32 PairIndex = INDEX_NONE;
	int32 PolicyVersion = 0;
	int32 LastEpisode = 0;
	int32 LastStep = 0;
	bool bLastTerminal = false;
	int64 ExecutedActions = 0;
	int64 CommittedUpdates = 0;
	int32 CompletedEpisodes = 0;
	int32 EpisodesAtBarrier = 0;
	double SimulationSeconds = 0.0;
	double WaitingSince = 0.0;
	double TotalWaitSeconds = 0.0;
	bool bFinished = false;
	TArray<FDSimSyncQTransition> Buffer;
	TMap<int32, TArray<float>> PolicySnapshot;
};

/** Game-thread-only barrier and authoritative tabular Q updater. No actor/UObject access. */
class FDSimSynchronizedQCore
{
public:
	bool Configure(const TArray<int32>& PairIndices, int32 InInterval, float InAlpha, float InGamma, float InInitialQ = 0.0f);
	bool ConfigureEpisodes(const TArray<int32>& PairIndices, int32 InInterval, float InAlpha, float InGamma, float InInitialQ = 0.0f);
	bool Record(const FDSimSyncQTransition& Transition, double NowSeconds);
	bool CompleteEpisode(int32 PairIndex, int32 EpisodeId, double NowSeconds);
	bool SetSimulationSeconds(int32 PairIndex, double Seconds);
	bool FinishCollector(int32 PairIndex, double NowSeconds);
	bool IsBlocked(int32 PairIndex) const;
	bool CanSynchronize() const;
	bool Synchronize(double NowSeconds);
	float GetPolicyQ(int32 PairIndex, int32 State, EBotAction Action) const;
	bool SelectAction(int32 PairIndex, int32 State, float Epsilon, FRandomStream& Random, EBotAction& OutAction) const;
	static bool StateFromObservation(const FDSimObservation& Observation, int32& OutState, int32 StateVersion = 1);
	static float TerminalReward(EDSimEpisodeFinishReason Reason);
	bool InstallTable(const TMap<int32, TArray<float>>& Table, int32 Version, int64 UpdateCount);
	float GetGlobalQ(int32 State, EBotAction Action) const;
	const FDSimSyncQCollector* GetCollector(int32 PairIndex) const { return Collectors.Find(PairIndex); }
	int32 GetPolicyVersion() const { return PolicyVersion; }
	int64 GetAppliedTransitions() const { return AppliedTransitions; }
	int64 GetBarrierCount() const { return BarrierCount; }
	double GetBarrierSeconds() const { return BarrierSeconds; }
	const TMap<int32, TArray<float>>& GetGlobalTable() const { return GlobalQ; }
	const TArray<FDSimSyncQTransition>& GetLastCommittedBatch() const { return LastCommittedBatch; }
private:
	static int32 ActionSlot(EBotAction Action);
	float ReadQ(const TMap<int32, TArray<float>>& Table, int32 State, EBotAction Action) const;
	TArray<float>& EnsureState(int32 State);
	TMap<int32, FDSimSyncQCollector> Collectors;
	TMap<int32, TArray<float>> GlobalQ;
	TArray<FDSimSyncQTransition> LastCommittedBatch;
	int32 Interval = 0;
	bool bEpisodeBarrier = false;
	float Alpha = 0.0f;
	float Gamma = 0.0f;
	float InitialQ = 0.0f;
	int32 PolicyVersion = 0;
	int64 AppliedTransitions = 0;
	int64 BarrierCount = 0;
	double BarrierSeconds = 0.0;
};
