#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/ML/DSimTDQLearningAlgorithmComponent.h"
#include "DSim/AI/ML/DSimSarsaAlgorithmComponent.h"
#include "DSim/AI/ML/DSimDoubleQLearningAlgorithmComponent.h"
#include "DSim/AI/ML/DSimReinforcementLearningComp.h"
#include "DSim/AI/Training/DSimSimulationManager.h"
#include "DSim/AI/Training/DSimSynchronizedQCore.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

void UDSimCppPolicyBackend::Initialize(UDSimBotTrainingAlgorithmComponent* InAlgorithm)
{
	Algorithm = InAlgorithm;
	bTacticalTDV1 = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularTDV1"));
	bTacticalSarsaV1 = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularSarsaV1"));
	bTacticalDoubleQV1 = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularDoubleQV1"));
	bTacticalEpisodicV1 = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularEpisodicV1"));
	FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalStateEncodingVersion="), TacticalStateEncodingVersion);
	bTacticalDecisionTrace = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalDecisionTrace"));
	if (TacticalStateEncodingVersion != 1 && TacticalStateEncodingVersion != 2)
		UE_LOG(LogTemp, Fatal, TEXT("Unsupported tactical state encoding version %d"), TacticalStateEncodingVersion);
	if (static_cast<int>(bTacticalTDV1) + static_cast<int>(bTacticalSarsaV1) +
		static_cast<int>(bTacticalDoubleQV1) + static_cast<int>(bTacticalEpisodicV1) > 1)
		UE_LOG(LogTemp, Fatal, TEXT("Only one tactical tabular algorithm may be selected"));
	if (bTacticalTDV1)
	{
		UDSimTDQLearningAlgorithmComponent* TD = Cast<UDSimTDQLearningAlgorithmComponent>(Algorithm);
		if (!TD) UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Expected TD component"));
		if (!TD->SetTacticalStateEncodingVersion(TacticalStateEncodingVersion)) UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Incompatible state-encoding table"));
	}
	if (bTacticalSarsaV1)
	{
		UDSimSarsaAlgorithmComponent* Sarsa = Cast<UDSimSarsaAlgorithmComponent>(Algorithm);
		if (!Sarsa || !Sarsa->SetTacticalStateEncodingVersion(TacticalStateEncodingVersion))
			UE_LOG(LogTemp, Fatal, TEXT("[TacticalSarsaV1] Expected compatible SARSA component/table"));
	}
	if (bTacticalDoubleQV1)
	{
		auto* DoubleQ = Cast<UDSimDoubleQLearningAlgorithmComponent>(Algorithm);
		if (!DoubleQ || !DoubleQ->SetTacticalStateEncodingVersion(TacticalStateEncodingVersion))
			UE_LOG(LogTemp, Fatal, TEXT("[TacticalDoubleQV1] Expected compatible Double Q component/tables"));
	}
	if (bTacticalEpisodicV1)
	{
		auto* Episodic = Cast<UDSimReinforcementLearningComp>(Algorithm);
		if (!Episodic || !Episodic->SetTacticalStateEncodingVersion(TacticalStateEncodingVersion))
			UE_LOG(LogTemp, Fatal, TEXT("[TacticalEpisodicV1] Expected compatible Episodic component/table"));
	}
	FParse::Value(FCommandLine::Get(), TEXT("DSimScriptedPolicy="), ScriptedPolicy);
	if (!ScriptedPolicy.IsEmpty() && ScriptedPolicy!=TEXT("TowardGoal") && ScriptedPolicy!=TEXT("TowardCover") &&
		ScriptedPolicy!=TEXT("Cycle") && ScriptedPolicy!=TEXT("CoverThenGoal") && ScriptedPolicy!=TEXT("Random"))
		UE_LOG(LogTemp,Fatal,TEXT("Unsupported scripted policy: %s"),*ScriptedPolicy);
}

void UDSimCppPolicyBackend::BeginEpisode(const FDSimStepId& Id)
{
	UDSimPolicyBackend::BeginEpisode(Id);
	bTacticalPending = bTacticalActionAccepted = false;
	TacticalCurrentId = Id;
	TacticalSelectedAction = EBotAction::None;
	ScriptedStep=0;
	int32 BaseSeed=0;
	FParse::Value(FCommandLine::Get(), TEXT("DSimScenarioSeed="), BaseSeed);
	ScriptedRandomStream.Initialize(BaseSeed + Id.EpisodeId * 7919 + Id.Agent.ArenaId * 104729);
}

void UDSimCppPolicyBackend::SetGoalPosition(const FVector& Goal)
{
	if (IsValid(Algorithm)) Algorithm->SetGoalPosition(Goal);
}

bool UDSimCppPolicyBackend::SelectAction(const FDSimObservation& Observation, const FDSimActionSpec& Spec, FDSimAction& OutAction)
{
	if (!IsValid(Algorithm)) return false;
	OutAction.Kind = EDSimActionKind::Discrete;
	if (bTacticalTDV1 || bTacticalSarsaV1 || bTacticalDoubleQV1 || bTacticalEpisodicV1)
	{
		if (Spec.DiscreteActions.Num() != 3 || !ScriptedPolicy.IsEmpty()) return false;
		int32 DecisionPackedState = 0;
		if (bTacticalDecisionTrace && !FDSimSynchronizedQCore::StateFromObservation(Observation, DecisionPackedState, TacticalStateEncodingVersion))
			UE_LOG(LogTemp, Fatal, TEXT("[TacticalDecision] Invalid decision observation"));
		auto DecisionValues = [this, &DecisionPackedState]() -> FVector
		{
			return bTacticalSarsaV1 ? CastChecked<UDSimSarsaAlgorithmComponent>(Algorithm)->GetTacticalQValues(DecisionPackedState) :
				bTacticalDoubleQV1 ? CastChecked<UDSimDoubleQLearningAlgorithmComponent>(Algorithm)->GetTacticalQValues(DecisionPackedState) :
				bTacticalEpisodicV1 ? CastChecked<UDSimReinforcementLearningComp>(Algorithm)->GetTacticalQValues(DecisionPackedState) :
				CastChecked<UDSimTDQLearningAlgorithmComponent>(Algorithm)->GetTacticalQValues(DecisionPackedState);
		};
		FVector QAtSelection = FVector::ZeroVector;
		// SARSA chooses a' before updating the pending transition. The chosen action
		// is retained and must be the one accepted by the environment.
		if (bTacticalSarsaV1)
		{
			if (!CastChecked<UDSimSarsaAlgorithmComponent>(Algorithm)->SelectTacticalV1Action(Observation, OutAction.DiscreteAction)) return false;
			if (bTacticalDecisionTrace) QAtSelection = DecisionValues();
		}
		else
		{
			if (bTacticalPending)
			{
				const bool bApplied = bTacticalDoubleQV1 ?
					CastChecked<UDSimDoubleQLearningAlgorithmComponent>(Algorithm)->ApplyTacticalV1Transition(TacticalPending) :
					bTacticalEpisodicV1 ? CastChecked<UDSimReinforcementLearningComp>(Algorithm)->ApplyTacticalV1Transition(TacticalPending) :
					CastChecked<UDSimTDQLearningAlgorithmComponent>(Algorithm)->ApplyTacticalV1Transition(TacticalPending);
				if (!bApplied)
					UE_LOG(LogTemp, Fatal, TEXT("[TacticalTabularV1] Invalid previous finalized transition"));
				bTacticalPending = false;
			}
			if (!(bTacticalDoubleQV1 ?
				CastChecked<UDSimDoubleQLearningAlgorithmComponent>(Algorithm)->SelectTacticalV1Action(Observation, OutAction.DiscreteAction) :
				bTacticalEpisodicV1 ? CastChecked<UDSimReinforcementLearningComp>(Algorithm)->SelectTacticalV1Action(Observation, OutAction.DiscreteAction) :
				CastChecked<UDSimTDQLearningAlgorithmComponent>(Algorithm)->SelectTacticalV1Action(Observation, OutAction.DiscreteAction))) return false;
			if (bTacticalDecisionTrace) QAtSelection = DecisionValues();
		}
		if (bTacticalSarsaV1 && bTacticalPending)
		{
			int32 OutcomeState = 0, DecisionState = 0;
			if (!FDSimSynchronizedQCore::StateFromObservation(TacticalPending.Observation, OutcomeState, TacticalStateEncodingVersion) ||
				!FDSimSynchronizedQCore::StateFromObservation(Observation, DecisionState, TacticalStateEncodingVersion) || OutcomeState != DecisionState)
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalSarsaV1] Outcome state differs from next behavior decision state"));
			if (!CastChecked<UDSimSarsaAlgorithmComponent>(Algorithm)->ApplyTacticalV1Transition(TacticalPending, OutAction.DiscreteAction))
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalSarsaV1] Invalid previous finalized transition"));
			bTacticalPending = false;
		}
		TacticalSelectedObservation = Observation;
		TacticalSelectedAction = OutAction.DiscreteAction;
		if (bTacticalDecisionTrace)
		{
			TArray<FString> Features;
			for (float Value : Observation.Values) Features.Add(FString::SanitizeFloat(Value));
			UE_LOG(LogTemp, Display, TEXT("[TacticalDecision] Run=%d Pair=%d Episode=%d Step=%d Encoding=%d State=%d Observation=%s CoverAvailable=%d CoverBetween=%d DroneX=%.6f DroneY=%.6f DronePresent=%d Action=%d QGoal=%.9g QCover=%.9g QRandom=%.9g"),
				TacticalCurrentId.Agent.RunId, TacticalCurrentId.Agent.PairIndex, TacticalCurrentId.EpisodeId, TacticalCurrentId.StepIndex,
				TacticalStateEncodingVersion, DecisionPackedState, *FString::Join(Features, TEXT("|")), Observation.Values[10] > 0.5f,
				Observation.Values[12] > 0.5f, Observation.Values[2], Observation.Values[3], Observation.Values[6] > 0.5f,
				static_cast<int32>(OutAction.DiscreteAction), QAtSelection.X, QAtSelection.Y, QAtSelection.Z);
		}
		OutAction.ContinuousValues.Reset();
		return true;
	}
	if (ScriptedPolicy==TEXT("TowardGoal")) OutAction.DiscreteAction=EBotAction::TowardGoal;
	else if (ScriptedPolicy==TEXT("TowardCover")) OutAction.DiscreteAction=EBotAction::TowardCover;
	else if (ScriptedPolicy==TEXT("Cycle")) OutAction.DiscreteAction=static_cast<EBotAction>(1+(ScriptedStep++ % 3));
	else if (ScriptedPolicy==TEXT("CoverThenGoal")) OutAction.DiscreteAction=ScriptedStep++ < 12 ? EBotAction::TowardCover : EBotAction::TowardGoal;
	else if (ScriptedPolicy==TEXT("Random")) OutAction.DiscreteAction=static_cast<EBotAction>(ScriptedRandomStream.RandRange(1,3));
	else OutAction.DiscreteAction = Algorithm->RequestTrainingAction();
	OutAction.ContinuousValues.Reset();
	return true;
}

void UDSimCppPolicyBackend::RecordAction(const FDSimAction& Action)
{
	if (IsValid(Algorithm)) Algorithm->RecordSelectedAction(Action.DiscreteAction);
	if (bTacticalTDV1 || bTacticalSarsaV1 || bTacticalDoubleQV1 || bTacticalEpisodicV1)
	{
		if (Action.DiscreteAction != TacticalSelectedAction || bTacticalActionAccepted)
			UE_LOG(LogTemp, Fatal, TEXT("[TacticalTabularV1] Rejected or duplicate action identity"));
		bTacticalActionAccepted = true;
		if (bTacticalDecisionTrace)
			UE_LOG(LogTemp, Display, TEXT("[TacticalDecisionAccepted] Run=%d Pair=%d Episode=%d Step=%d Action=%d"),
				TacticalCurrentId.Agent.RunId, TacticalCurrentId.Agent.PairIndex, TacticalCurrentId.EpisodeId,
				TacticalCurrentId.StepIndex, static_cast<int32>(Action.DiscreteAction));
	}
}

void UDSimCppPolicyBackend::AddReward(float Reward)
{
	if (!IsValid(Algorithm)) return;
	if (bTacticalTDV1 || bTacticalSarsaV1 || bTacticalDoubleQV1 || bTacticalEpisodicV1)
	{
		UDSimPolicyBackend::AddReward(Reward);
		Algorithm->RecordTrainingReward(Reward);
		return;
	}
	Algorithm->AddTrainingReward(Reward);
	Algorithm->RecordTrainingReward(Reward);
}

float UDSimCppPolicyBackend::GetEpisodeReward() const
{
	return (bTacticalTDV1 || bTacticalSarsaV1 || bTacticalDoubleQV1 || bTacticalEpisodicV1) ? UDSimPolicyBackend::GetEpisodeReward() :
		(IsValid(Algorithm) ? Algorithm->GetCurrentEpisodeSummary().TotalReward : 0.0f);
}

void UDSimCppPolicyBackend::EndEpisode(EDSimEpisodeFinishReason Reason)
{
	if (bTacticalTDV1 || bTacticalSarsaV1 || bTacticalDoubleQV1 || bTacticalEpisodicV1)
	{
		UDSimPolicyBackend::AddReward(FDSimSynchronizedQCore::TerminalReward(Reason));
		return;
	}
	if (IsValid(Algorithm)) Algorithm->EndEpisode(Reason);
}

void UDSimCppPolicyBackend::OnTransition(const FDSimStepResult& Result)
{
	if (!bTacticalTDV1 && !bTacticalSarsaV1 && !bTacticalDoubleQV1 && !bTacticalEpisodicV1) return;
	if (!bTacticalActionAccepted || Result.Action.DiscreteAction != TacticalSelectedAction || bTacticalPending ||
		Result.Id.Agent.RunId != TacticalCurrentId.Agent.RunId ||
		Result.Id.Agent.PairIndex != TacticalCurrentId.Agent.PairIndex ||
		Result.Id.EpisodeId != TacticalCurrentId.EpisodeId || Result.Id.StepIndex != TacticalCurrentId.StepIndex ||
		Result.StartObservation.SchemaVersion != TacticalSelectedObservation.SchemaVersion ||
		Result.StartObservation.FeatureNames != TacticalSelectedObservation.FeatureNames ||
		Result.StartObservation.Values != TacticalSelectedObservation.Values)
		UE_LOG(LogTemp, Fatal, TEXT("[TacticalTabularV1] Transition/action/observation mismatch"));
	TacticalPending = Result;
	bTacticalPending = true;
	if (bTacticalDecisionTrace)
		UE_LOG(LogTemp, Display, TEXT("[TacticalDecisionFinalized] Run=%d Pair=%d Episode=%d Step=%d Action=%d Reward=%.9g Terminal=%d Truncated=%d"),
			Result.Id.Agent.RunId, Result.Id.Agent.PairIndex, Result.Id.EpisodeId, Result.Id.StepIndex,
			static_cast<int32>(Result.Action.DiscreteAction), Result.Reward, Result.bTerminated, Result.bTruncated);
	bTacticalActionAccepted = false;
	++TacticalCurrentId.StepIndex;
}

void UDSimCppPolicyBackend::OnEpisodeCompleted(const FDSimEpisodeResult& Result)
{
	if (!bTacticalTDV1 && !bTacticalSarsaV1 && !bTacticalDoubleQV1 && !bTacticalEpisodicV1) return;
	if (Result.FinishReason == EDSimEpisodeFinishReason::StoppedManually ||
		Result.FinishReason == EDSimEpisodeFinishReason::ExternalPolicyError)
	{
		bTacticalPending = false;
		return;
	}
	if (!bTacticalPending || !FMath::IsFinite(Result.UnassignedReward))
		UE_LOG(LogTemp, Fatal, TEXT("[TacticalTabularV1] Natural terminal has no pending executed action"));
	TacticalPending.Reward += Result.UnassignedReward;
	TacticalPending.bTerminated = Result.FinishReason != EDSimEpisodeFinishReason::Timeout;
	TacticalPending.bTruncated = Result.FinishReason == EDSimEpisodeFinishReason::Timeout;
	TacticalPending.FinishReason = Result.FinishReason;
	if (bTacticalDecisionTrace)
		UE_LOG(LogTemp, Display, TEXT("[TacticalDecisionTerminal] Run=%d Pair=%d Episode=%d Step=%d Action=%d Reward=%.9g Terminal=%d Truncated=%d Reason=%d"),
			TacticalPending.Id.Agent.RunId, TacticalPending.Id.Agent.PairIndex, TacticalPending.Id.EpisodeId,
			TacticalPending.Id.StepIndex, static_cast<int32>(TacticalPending.Action.DiscreteAction),
			TacticalPending.Reward, TacticalPending.bTerminated, TacticalPending.bTruncated, static_cast<int32>(Result.FinishReason));
	const bool bApplied = bTacticalSarsaV1 ?
		CastChecked<UDSimSarsaAlgorithmComponent>(Algorithm)->ApplyTacticalV1Transition(TacticalPending, EBotAction::None) :
		bTacticalDoubleQV1 ? CastChecked<UDSimDoubleQLearningAlgorithmComponent>(Algorithm)->ApplyTacticalV1Transition(TacticalPending) :
		bTacticalEpisodicV1 ? CastChecked<UDSimReinforcementLearningComp>(Algorithm)->ApplyTacticalV1Transition(TacticalPending) :
		CastChecked<UDSimTDQLearningAlgorithmComponent>(Algorithm)->ApplyTacticalV1Transition(TacticalPending);
	if (!bApplied)
		UE_LOG(LogTemp, Fatal, TEXT("[TacticalTabularV1] Invalid natural terminal transition"));
	bTacticalPending = false;
	Algorithm->EndEpisode(Result.FinishReason);
}

void UDSimSynchronizedQPolicyBackend::Initialize(ADSimSimulationManager* InManager, int32 InPairIndex)
{
	Manager = InManager;
	PairIndex = InPairIndex;
	bPendingTransition = false;
	CurrentDecisionVersion = PendingDecisionVersion = 0;
}

void UDSimSynchronizedQPolicyBackend::BeginEpisode(const FDSimStepId& Id)
{
	UDSimPolicyBackend::BeginEpisode(Id);
	CurrentId = Id;
	bPendingTransition = false;
}

bool UDSimSynchronizedQPolicyBackend::SelectAction(const FDSimObservation& Observation, const FDSimActionSpec& Spec, FDSimAction& OutAction)
{
	if (!IsValid(Manager) || Spec.DiscreteActions.Num() != 3) return false;
	Manager->LogSynchronizedActionStage(PairIndex, CurrentId.EpisodeId, CurrentId.StepIndex, TEXT("ActionRequested"));
	// An accepted-action quota is an administrative boundary, not a terminal
	// event. Keep the final completed action pending until a natural terminal
	// notification can attach its reward; a rejected new decision must not
	// consume that action or force a premature barrier commit.
	if (bPendingTransition && Manager->WouldSynchronizedActionReachBudget(PairIndex, 1)) return false;
	// Like legacy TD Q-learning, hold the last completed action until its next
	// decision or episode end so a later terminal reward belongs to that action.
	if (bPendingTransition)
	{
		Manager->RecordSynchronizedTransition(PendingTransition, PendingDecisionVersion);
		bPendingTransition = false;
	}
	if (Manager->IsSynchronizedPolicyBlocked(PairIndex)) return false;
	OutAction.Kind = EDSimActionKind::Discrete;
	if (!Manager->SelectSynchronizedAction(PairIndex, Observation, OutAction.DiscreteAction)) return false;
	CurrentDecisionVersion = Manager->GetSynchronizedPolicyVersion(PairIndex);
	return true;
}

void UDSimSynchronizedQPolicyBackend::RecordAction(const FDSimAction& Action)
{
	if (!IsValid(Manager)) return;
	Manager->LogSynchronizedActionStage(PairIndex, CurrentId.EpisodeId, CurrentId.StepIndex, TEXT("ActionAccepted"));
	Manager->LogSynchronizedActionStage(PairIndex, CurrentId.EpisodeId, CurrentId.StepIndex, TEXT("ActionExecuting"));
}

void UDSimSynchronizedQPolicyBackend::EndEpisode(EDSimEpisodeFinishReason Reason)
{
	if (IsValid(Manager)) EpisodeReward += Manager->GetSynchronizedTerminalReward(Reason);
}

void UDSimSynchronizedQPolicyBackend::OnTransition(const FDSimStepResult& Result)
{
	if (!IsValid(Manager)) return;
	Manager->LogSynchronizedActionStage(PairIndex, Result.Id.EpisodeId, Result.Id.StepIndex, TEXT("AwaitingOutcome"));
	if (bPendingTransition) Manager->RecordSynchronizedTransition(PendingTransition, PendingDecisionVersion);
	PendingTransition = Result;
	PendingDecisionVersion = CurrentDecisionVersion;
	bPendingTransition = true;
	CurrentId.StepIndex = Result.Id.StepIndex + 1;
}

void UDSimSynchronizedQPolicyBackend::OnEpisodeCompleted(const FDSimEpisodeResult& Result)
{
	if (!IsValid(Manager) || !bPendingTransition) return;
	if (Result.FinishReason == EDSimEpisodeFinishReason::StoppedManually ||
		Result.FinishReason == EDSimEpisodeFinishReason::ExternalPolicyError)
	{
		UE_LOG(LogTemp, Warning, TEXT("[SharedQ] Aborted pending action not learned pair=%d episode=%d step=%d"),
			PairIndex, PendingTransition.Id.EpisodeId, PendingTransition.Id.StepIndex);
		Manager->LogSynchronizedActionStage(PairIndex, PendingTransition.Id.EpisodeId, PendingTransition.Id.StepIndex, TEXT("Aborted"));
		bPendingTransition = false;
		return;
	}
	PendingTransition.Reward += Result.UnassignedReward;
	PendingTransition.bTerminated = Result.FinishReason == EDSimEpisodeFinishReason::GoalReached ||
		Result.FinishReason == EDSimEpisodeFinishReason::BotKilledByDrone ||
		Result.FinishReason == EDSimEpisodeFinishReason::DroneCrashed;
	PendingTransition.bTruncated = Result.FinishReason == EDSimEpisodeFinishReason::Timeout;
	PendingTransition.bAborted = Result.FinishReason == EDSimEpisodeFinishReason::StoppedManually ||
		Result.FinishReason == EDSimEpisodeFinishReason::ExternalPolicyError;
	PendingTransition.FinishReason = Result.FinishReason;
	Manager->RecordSynchronizedTransition(PendingTransition, PendingDecisionVersion, Result.UnassignedReward);
	bPendingTransition = false;
}
