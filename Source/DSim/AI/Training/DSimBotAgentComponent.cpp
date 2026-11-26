#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSim/AI/DSimCharacterAIController.h"
#include "DSim/Character/DSimCharacter.h"
#include "BehaviorTree/BlackboardComponent.h"

UDSimBotAgentComponent::UDSimBotAgentComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
}

void UDSimBotAgentComponent::BeginEpisode(const FDSimStepId& InitialId, UDSimBotTrainingAlgorithmComponent* InAlgorithm)
{
	if (bEpisodeActive) return;
	CurrentId = InitialId;
	CurrentId.StepIndex = 0;
	PendingAction = FDSimAction();
	PendingObservation = FDSimObservation();
	LastPublishedReward = 0.0f;
	AcceptedActions = 0;
	CompletedActions = 0;
	bActionPending = false;
	Backend = ConfiguredBackend;
	if (!IsValid(Backend) && IsValid(InAlgorithm))
	{
		UDSimCppPolicyBackend* CppBackend = NewObject<UDSimCppPolicyBackend>(this);
		CppBackend->Initialize(InAlgorithm);
		Backend = CppBackend;
	}
	bEpisodeActive = IsValid(Backend);
	if (bEpisodeActive) Backend->BeginEpisode();
}

void UDSimBotAgentComponent::SetPolicyBackend(UDSimPolicyBackend* InBackend)
{
	if (!bEpisodeActive) ConfiguredBackend = InBackend;
}

bool UDSimBotAgentComponent::DequeueTransition(FDSimStepResult& OutResult)
{
	if (CompletedTransitions.IsEmpty()) return false;
	OutResult = CompletedTransitions[0];
	CompletedTransitions.RemoveAt(0);
	return true;
}

FDSimObservation UDSimBotAgentComponent::Observe() const
{
	FDSimObservation Result;
	Result.FeatureNames = {TEXT("goal_dx"), TEXT("goal_dy"), TEXT("drone_dx"), TEXT("drone_dy"), TEXT("velocity_x"), TEXT("velocity_y"), TEXT("drone_valid")};
	Result.Values.Init(0.0f, Result.FeatureNames.Num());
	const ADSimCharacter* Bot = Cast<ADSimCharacter>(GetOwner());
	const ADSimCharacterAIController* Controller = Bot ? Cast<ADSimCharacterAIController>(Bot->GetController()) : nullptr;
	const UBlackboardComponent* Blackboard = Controller ? Controller->GetBlackboardComponent() : nullptr;
	if (!Bot || !Blackboard) return Result;
	const FVector Position = Bot->GetActorLocation();
	const FVector Goal = Blackboard->GetValueAsVector(AIBlackboardKeys::GoalLocation);
	const AActor* Drone = Cast<AActor>(Blackboard->GetValueAsObject(AIBlackboardKeys::DroneActor));
	const FVector GoalDelta = Goal - Position;
	const FVector DroneDelta = IsValid(Drone) ? Drone->GetActorLocation() - Position : FVector::ZeroVector;
	const FVector Velocity = Bot->GetVelocity();
	// Unreal units are centimeters. Fixed scale keeps the schema stable across episodes.
	Result.Values = {static_cast<float>(GoalDelta.X / 10000.0), static_cast<float>(GoalDelta.Y / 10000.0),
		static_cast<float>(DroneDelta.X / 10000.0), static_cast<float>(DroneDelta.Y / 10000.0),
		static_cast<float>(Velocity.X / 1000.0), static_cast<float>(Velocity.Y / 1000.0), IsValid(Drone) ? 1.0f : 0.0f};
	return Result;
}

FDSimActionSpec UDSimBotAgentComponent::GetActionSpec() const
{
	FDSimActionSpec Spec;
	Spec.DiscreteActions = {EBotAction::TowardGoal, EBotAction::TowardCover, EBotAction::RandomMove};
	return Spec;
}

bool UDSimBotAgentComponent::RequestAction(FDSimAction& OutAction)
{
	if (!bEpisodeActive || !IsValid(Backend) || bActionPending) return false;
	if (!Backend->SelectAction(Observe(), GetActionSpec(), OutAction)) return false;
	return SubmitAction(OutAction);
}

bool UDSimBotAgentComponent::SubmitAction(const FDSimAction& Action)
{
	if (!bEpisodeActive || !IsValid(Backend) || bActionPending || Action.Kind != EDSimActionKind::Discrete ||
		(!GetActionSpec().DiscreteActions.Contains(Action.DiscreteAction) &&
		!(Backend->AllowsLegacyNone() && Action.DiscreteAction == EBotAction::None))) return false;
	PendingAction = Action;
	PendingObservation = Observe();
	bActionPending = true;
	++AcceptedActions;
	Backend->RecordAction(Action);
	return true;
}

void UDSimBotAgentComponent::AddReward(float Reward)
{
	if (bEpisodeActive && IsValid(Backend)) Backend->AddReward(Reward);
}

void UDSimBotAgentComponent::PublishTransition(const FDSimAction& Action, EDSimEpisodeFinishReason Reason)
{
	FDSimStepResult Result;
	Result.Id = CurrentId;
	Result.StartObservation = bActionPending ? PendingObservation : Observe();
	Result.Observation = Observe();
	Result.Action = Action;
	const float TotalReward = Backend->GetEpisodeReward();
	Result.Reward = TotalReward - LastPublishedReward;
	LastPublishedReward = TotalReward;
	if (bActionPending) ++CompletedActions;
	Result.FinishReason = Reason;
	Result.bTerminated = Reason == EDSimEpisodeFinishReason::GoalReached ||
		Reason == EDSimEpisodeFinishReason::BotKilledByDrone || Reason == EDSimEpisodeFinishReason::DroneCrashed;
	Result.bTruncated = Reason == EDSimEpisodeFinishReason::Timeout;
	Result.bAborted = Reason == EDSimEpisodeFinishReason::StoppedManually;
	CompletedTransitions.Add(Result);
	OnTransitionCompleted.Broadcast(Result);
	bActionPending = false;
	++CurrentId.StepIndex;
}

bool UDSimBotAgentComponent::CompleteTransition()
{
	if (!bEpisodeActive || !bActionPending) return false;
	PublishTransition(PendingAction, EDSimEpisodeFinishReason::Unknown);
	return true;
}

bool UDSimBotAgentComponent::FinishEpisode(EDSimEpisodeFinishReason Reason)
{
	if (!bEpisodeActive) return false;
	bEpisodeActive = false;
	// EndEpisode is the sole source of the terminal reward for the C++ adapter.
	Backend->EndEpisode(Reason);
	// A terminal event with None carries rewards accrued outside an action interval.
	PublishTransition(bActionPending ? PendingAction : FDSimAction(), Reason);
	ensureMsgf(AcceptedActions == CompletedActions, TEXT("Bot agent lost an accepted action"));
	ensureMsgf(FMath::IsNearlyEqual(LastPublishedReward, Backend->GetEpisodeReward(), KINDA_SMALL_NUMBER),
		TEXT("Bot agent transition rewards do not match episode reward"));
	Backend = nullptr;
	return true;
}
