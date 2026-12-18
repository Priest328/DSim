#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/Training/DSimSimulationManager.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

void UDSimCppPolicyBackend::Initialize(UDSimBotTrainingAlgorithmComponent* InAlgorithm)
{
	Algorithm = InAlgorithm;
	FParse::Value(FCommandLine::Get(), TEXT("DSimScriptedPolicy="), ScriptedPolicy);
	if (!ScriptedPolicy.IsEmpty() && ScriptedPolicy!=TEXT("TowardGoal") && ScriptedPolicy!=TEXT("Cycle"))
		UE_LOG(LogTemp,Fatal,TEXT("Unsupported scripted policy: %s"),*ScriptedPolicy);
}

void UDSimCppPolicyBackend::SetGoalPosition(const FVector& Goal)
{
	if (IsValid(Algorithm)) Algorithm->SetGoalPosition(Goal);
}

bool UDSimCppPolicyBackend::SelectAction(const FDSimObservation&, const FDSimActionSpec&, FDSimAction& OutAction)
{
	if (!IsValid(Algorithm)) return false;
	OutAction.Kind = EDSimActionKind::Discrete;
	if (ScriptedPolicy==TEXT("TowardGoal")) OutAction.DiscreteAction=EBotAction::TowardGoal;
	else if (ScriptedPolicy==TEXT("Cycle")) OutAction.DiscreteAction=static_cast<EBotAction>(1+(ScriptedStep++ % 3));
	else OutAction.DiscreteAction = Algorithm->RequestTrainingAction();
	OutAction.ContinuousValues.Reset();
	return true;
}

void UDSimCppPolicyBackend::RecordAction(const FDSimAction& Action)
{
	if (IsValid(Algorithm)) Algorithm->RecordSelectedAction(Action.DiscreteAction);
}

void UDSimCppPolicyBackend::AddReward(float Reward)
{
	if (!IsValid(Algorithm)) return;
	Algorithm->AddTrainingReward(Reward);
	Algorithm->RecordTrainingReward(Reward);
}

float UDSimCppPolicyBackend::GetEpisodeReward() const
{
	return IsValid(Algorithm) ? Algorithm->GetCurrentEpisodeSummary().TotalReward : 0.0f;
}

void UDSimCppPolicyBackend::EndEpisode(EDSimEpisodeFinishReason Reason)
{
	if (IsValid(Algorithm)) Algorithm->EndEpisode(Reason);
}

void UDSimSynchronizedQPolicyBackend::Initialize(ADSimSimulationManager* InManager, int32 InPairIndex)
{
	Manager = InManager;
	PairIndex = InPairIndex;
	bPendingTransition = false;
	CurrentDecisionVersion = PendingDecisionVersion = 0;
}

bool UDSimSynchronizedQPolicyBackend::SelectAction(const FDSimObservation& Observation, const FDSimActionSpec& Spec, FDSimAction& OutAction)
{
	if (!IsValid(Manager) || Spec.DiscreteActions.Num() != 3) return false;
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

void UDSimSynchronizedQPolicyBackend::EndEpisode(EDSimEpisodeFinishReason Reason)
{
	if (IsValid(Manager)) EpisodeReward += Manager->GetSynchronizedTerminalReward(Reason);
}

void UDSimSynchronizedQPolicyBackend::OnTransition(const FDSimStepResult& Result)
{
	if (!IsValid(Manager)) return;
	if (bPendingTransition) Manager->RecordSynchronizedTransition(PendingTransition, PendingDecisionVersion);
	PendingTransition = Result;
	PendingDecisionVersion = CurrentDecisionVersion;
	bPendingTransition = true;
}

void UDSimSynchronizedQPolicyBackend::OnEpisodeCompleted(const FDSimEpisodeResult& Result)
{
	if (!IsValid(Manager) || !bPendingTransition) return;
	if (Result.FinishReason == EDSimEpisodeFinishReason::StoppedManually ||
		Result.FinishReason == EDSimEpisodeFinishReason::ExternalPolicyError)
	{
		UE_LOG(LogTemp, Warning, TEXT("[SharedQ] Aborted pending action not learned pair=%d episode=%d step=%d"),
			PairIndex, PendingTransition.Id.EpisodeId, PendingTransition.Id.StepIndex);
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
