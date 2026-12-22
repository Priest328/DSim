#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/ML/DSimTDQLearningAlgorithmComponent.h"
#include "DSim/AI/Training/DSimSimulationManager.h"
#include "DSim/AI/Training/DSimSynchronizedQCore.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

void UDSimCppPolicyBackend::Initialize(UDSimBotTrainingAlgorithmComponent* InAlgorithm)
{
	Algorithm = InAlgorithm;
	bTacticalTDV1 = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularTDV1"));
	if (bTacticalTDV1)
	{
		UDSimTDQLearningAlgorithmComponent* TD = Cast<UDSimTDQLearningAlgorithmComponent>(Algorithm);
		if (!TD) UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Expected TD component"));
		if (!TD->SetTacticalV1Enabled(true)) UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Incompatible state-encoding table"));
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
	if (bTacticalTDV1)
	{
		if (Spec.DiscreteActions.Num() != 3 || !ScriptedPolicy.IsEmpty()) return false;
		if (bTacticalPending)
		{
			if (!CastChecked<UDSimTDQLearningAlgorithmComponent>(Algorithm)->ApplyTacticalV1Transition(TacticalPending))
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Invalid previous finalized transition"));
			bTacticalPending = false;
		}
		TacticalSelectedObservation = Observation;
		if (!CastChecked<UDSimTDQLearningAlgorithmComponent>(Algorithm)->SelectTacticalV1Action(Observation, OutAction.DiscreteAction)) return false;
		TacticalSelectedAction = OutAction.DiscreteAction;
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
	if (bTacticalTDV1)
	{
		if (Action.DiscreteAction != TacticalSelectedAction || bTacticalActionAccepted)
			UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Rejected or duplicate action identity"));
		bTacticalActionAccepted = true;
	}
}

void UDSimCppPolicyBackend::AddReward(float Reward)
{
	if (!IsValid(Algorithm)) return;
	if (bTacticalTDV1)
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
	return bTacticalTDV1 ? UDSimPolicyBackend::GetEpisodeReward() :
		(IsValid(Algorithm) ? Algorithm->GetCurrentEpisodeSummary().TotalReward : 0.0f);
}

void UDSimCppPolicyBackend::EndEpisode(EDSimEpisodeFinishReason Reason)
{
	if (bTacticalTDV1)
	{
		UDSimPolicyBackend::AddReward(FDSimSynchronizedQCore::TerminalReward(Reason));
		return;
	}
	if (IsValid(Algorithm)) Algorithm->EndEpisode(Reason);
}

void UDSimCppPolicyBackend::OnTransition(const FDSimStepResult& Result)
{
	if (!bTacticalTDV1) return;
	if (!bTacticalActionAccepted || Result.Action.DiscreteAction != TacticalSelectedAction || bTacticalPending ||
		Result.Id.Agent.RunId != TacticalCurrentId.Agent.RunId ||
		Result.Id.Agent.PairIndex != TacticalCurrentId.Agent.PairIndex ||
		Result.Id.EpisodeId != TacticalCurrentId.EpisodeId || Result.Id.StepIndex != TacticalCurrentId.StepIndex ||
		Result.StartObservation.SchemaVersion != TacticalSelectedObservation.SchemaVersion ||
		Result.StartObservation.FeatureNames != TacticalSelectedObservation.FeatureNames ||
		Result.StartObservation.Values != TacticalSelectedObservation.Values)
		UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Transition/action/observation mismatch"));
	TacticalPending = Result;
	bTacticalPending = true;
	bTacticalActionAccepted = false;
	++TacticalCurrentId.StepIndex;
}

void UDSimCppPolicyBackend::OnEpisodeCompleted(const FDSimEpisodeResult& Result)
{
	if (!bTacticalTDV1) return;
	if (Result.FinishReason == EDSimEpisodeFinishReason::StoppedManually ||
		Result.FinishReason == EDSimEpisodeFinishReason::ExternalPolicyError)
	{
		bTacticalPending = false;
		return;
	}
	if (!bTacticalPending || !FMath::IsFinite(Result.UnassignedReward))
		UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Natural terminal has no pending executed action"));
	TacticalPending.Reward += Result.UnassignedReward;
	TacticalPending.bTerminated = Result.FinishReason != EDSimEpisodeFinishReason::Timeout;
	TacticalPending.bTruncated = Result.FinishReason == EDSimEpisodeFinishReason::Timeout;
	TacticalPending.FinishReason = Result.FinishReason;
	if (!CastChecked<UDSimTDQLearningAlgorithmComponent>(Algorithm)->ApplyTacticalV1Transition(TacticalPending))
		UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Invalid natural terminal transition"));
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
