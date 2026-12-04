#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSim/AI/DSimCharacterAIController.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/Actors/DSimCoverActor.h"
#include "Components/SphereComponent.h"
#include "NavigationSystem.h"
#include "NavigationPath.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "DSim/AI/Training/DSimSimulationManager.h"
#include "DSim/Libraries/DSimBlueprintFunctionLibrary.h"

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
	TransitionReward = 0.0f;
	AcceptedActions = 0;
	CompletedActions = 0;
	TowardGoalCount = TowardCoverCount = RandomMoveCount = 0;
	LastEpisodeResult = FDSimEpisodeResult();
	CompletedTransitions.Reset();
	DiagnosticTransitionsEvicted = 0;
	bActionPending = false;
	Backend = ConfiguredBackend;
	if (!IsValid(Backend) && IsValid(InAlgorithm))
	{
		UDSimCppPolicyBackend* CppBackend = NewObject<UDSimCppPolicyBackend>(this);
		CppBackend->Initialize(InAlgorithm);
		Backend = CppBackend;
	}
	bEpisodeActive = IsValid(Backend);
	if (bEpisodeActive)
	{
		Backend->OnFailure.RemoveAll(this);
		Backend->OnFailure.AddUObject(this, &UDSimBotAgentComponent::HandlePolicyFailure);
		Backend->BeginEpisode(CurrentId);
	}
}

void UDSimBotAgentComponent::SetPolicyBackend(UDSimPolicyBackend* InBackend)
{
	if (!bEpisodeActive) ConfiguredBackend = InBackend;
}

bool UDSimBotAgentComponent::UsesAsynchronousPolicy() const
{
	return IsValid(Backend) && Backend->IsAsynchronous();
}

void UDSimBotAgentComponent::SetDecisionPaused(bool bPaused)
{
	if (ADSimSimulationManager* Manager = UDSimBlueprintFunctionLibrary::GetSimulationManager(this))
		Manager->SetPairDecisionPaused(CurrentId.Agent.PairIndex, bPaused);
}

void UDSimBotAgentComponent::SetBrainPaused(bool bPaused)
{
	if (ADSimSimulationManager* Manager = UDSimBlueprintFunctionLibrary::GetSimulationManager(this))
		Manager->SetPairBrainPaused(CurrentId.Agent.PairIndex, bPaused);
}

void UDSimBotAgentComponent::HandlePolicyFailure(const FString& Reason)
{
	if (!bEpisodeActive) return;
	UE_LOG(LogTemp, Error, TEXT("[BotAgent] External policy failure: %s"), *Reason);
	if (ADSimSimulationManager* Manager = UDSimBlueprintFunctionLibrary::GetSimulationManager(this))
		Manager->FinishEpisodeForPair(CurrentId.Agent.PairIndex, EDSimEpisodeFinishReason::ExternalPolicyError);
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
	Result.SchemaVersion = ObservationVersion;
	if (ObservationVersion == 2)
		Result.FeatureNames.Append({TEXT("cover_dx"), TEXT("cover_dy"), TEXT("cover_distance"),
			TEXT("cover_available"), TEXT("drone_distance"), TEXT("cover_between")});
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
	if (ObservationVersion == 2)
	{
		AActor* NearestCover = nullptr;
		float NearestDistance = TNumericLimits<float>::Max();
		if (Bot->CoverDetectionSphere)
		{
			TArray<AActor*> Covers;
			Bot->CoverDetectionSphere->GetOverlappingActors(Covers, ADSimCoverActor::StaticClass());
			UNavigationSystemV1* Nav = UNavigationSystemV1::GetCurrent(GetWorld());
			FNavLocation BotNav;
			if (Nav && Nav->ProjectPointToNavigation(Position, BotNav, FVector(300, 300, 500)))
			{
				for (AActor* Cover : Covers)
				{
					if (!IsValid(Cover)) continue;
					const float Distance = FVector::Dist2D(Position, Cover->GetActorLocation());
					if (Distance >= NearestDistance) continue;
					FNavLocation CoverNav;
					if (!Nav->ProjectPointToNavigation(Cover->GetActorLocation(), CoverNav, FVector(300, 300, 500))) continue;
					UNavigationPath* Path = UNavigationSystemV1::FindPathToLocationSynchronously(GetWorld(), BotNav.Location, CoverNav.Location);
					if (!Path || !Path->IsValid() || Path->IsPartial()) continue;
					NearestCover = Cover;
					NearestDistance = Distance;
				}
			}
		}
		FVector CoverDelta = FVector::ZeroVector;
		float bCoverBetween = 0.0f;
		if (NearestCover)
		{
			CoverDelta = NearestCover->GetActorLocation() - Position;
			if (IsValid(Drone))
			{
				const FVector2D ToDrone(DroneDelta.X, DroneDelta.Y);
				const FVector2D ToCover(CoverDelta.X, CoverDelta.Y);
				const float DroneLengthSquared = ToDrone.SizeSquared();
				if (DroneLengthSquared > KINDA_SMALL_NUMBER)
				{
					const float Projection = FVector2D::DotProduct(ToCover, ToDrone) / DroneLengthSquared;
					const FVector2D Lateral = ToCover - Projection * ToDrone;
					const FVector Bounds = NearestCover->GetComponentsBoundingBox().GetExtent();
					bCoverBetween = Projection > 0.0f && Projection < 1.0f &&
						Lateral.Size() <= FMath::Max(150.0f, FVector2D(Bounds.X, Bounds.Y).Size()) ? 1.0f : 0.0f;
				}
			}
		}
		Result.Values.Append({static_cast<float>(CoverDelta.X / 10000.0), static_cast<float>(CoverDelta.Y / 10000.0),
			NearestCover ? NearestDistance / 10000.0f : 0.0f, NearestCover ? 1.0f : 0.0f,
			IsValid(Drone) ? static_cast<float>(FVector::Dist2D(Position, Drone->GetActorLocation()) / 10000.0) : 0.0f,
			bCoverBetween});
	}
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
	const FDSimObservation CurrentObservation = Observe();
	if (!Backend->SelectAction(CurrentObservation, GetActionSpec(), OutAction)) return false;
	return SubmitActionWithObservation(OutAction, Backend->GetSelectedObservation(CurrentObservation));
}

void UDSimBotAgentComponent::SetGoalPosition(const FVector& Goal)
{
	if (bEpisodeActive && IsValid(Backend)) Backend->SetGoalPosition(Goal);
}

bool UDSimBotAgentComponent::SubmitAction(const FDSimAction& Action)
{
	return SubmitActionWithObservation(Action, Observe());
}

bool UDSimBotAgentComponent::SubmitActionWithObservation(const FDSimAction& Action, const FDSimObservation& StartObservation)
{
	if (!bEpisodeActive || !IsValid(Backend) || bActionPending || Action.Kind != EDSimActionKind::Discrete ||
		(!GetActionSpec().DiscreteActions.Contains(Action.DiscreteAction) &&
		!(Backend->AllowsLegacyNone() && Action.DiscreteAction == EBotAction::None))) return false;
	PendingAction = Action;
	PendingObservation = StartObservation;
	bActionPending = true;
	++AcceptedActions;
	switch (Action.DiscreteAction)
	{
	case EBotAction::TowardGoal: ++TowardGoalCount; break;
	case EBotAction::TowardCover: ++TowardCoverCount; break;
	case EBotAction::RandomMove: ++RandomMoveCount; break;
	default: break;
	}
	Backend->RecordAction(Action);
	return true;
}

void UDSimBotAgentComponent::AddReward(float Reward)
{
	if (ADSimSimulationManager* Manager = UDSimBlueprintFunctionLibrary::GetSimulationManager(this);
		Manager && Manager->IsPairDecisionPaused(CurrentId.Agent.PairIndex))
	{
		UE_LOG(LogTemp, Warning, TEXT("[GymPause] Suppressed reward %.4f while waiting for action"), Reward);
		return;
	}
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
	TransitionReward += Result.Reward;
	if (bActionPending) ++CompletedActions;
	Result.FinishReason = Reason;
	Result.bTerminated = Reason == EDSimEpisodeFinishReason::GoalReached ||
		Reason == EDSimEpisodeFinishReason::BotKilledByDrone || Reason == EDSimEpisodeFinishReason::DroneCrashed;
	Result.bTruncated = Reason == EDSimEpisodeFinishReason::Timeout;
	Result.bAborted = Reason == EDSimEpisodeFinishReason::StoppedManually || Reason == EDSimEpisodeFinishReason::ExternalPolicyError;
	bActionPending = false;
	++CurrentId.StepIndex;
	if (CompletedTransitions.Num() >= MaxDiagnosticTransitions)
	{
		CompletedTransitions.RemoveAt(0);
		++DiagnosticTransitionsEvicted;
		UE_LOG(LogTemp, Warning, TEXT("[BotAgent] Diagnostic transition history full; evicted %d entries. Backend already received the transition."), DiagnosticTransitionsEvicted);
	}
	CompletedTransitions.Add(Result);
	Backend->OnTransition(Result);
	OnTransitionCompleted.Broadcast(Result);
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
	if (bActionPending) PublishTransition(PendingAction, Reason);
	FDSimEpisodeResult EpisodeResult;
	EpisodeResult.Id = CurrentId;
	EpisodeResult.FinishReason = Reason;
	EpisodeResult.TotalReward = Backend->GetEpisodeReward();
	EpisodeResult.TransitionReward = TransitionReward;
	EpisodeResult.UnassignedReward = EpisodeResult.TotalReward - TransitionReward;
	EpisodeResult.AcceptedActions = AcceptedActions;
	EpisodeResult.CompletedActions = CompletedActions;
	EpisodeResult.TowardGoalCount = TowardGoalCount;
	EpisodeResult.TowardCoverCount = TowardCoverCount;
	EpisodeResult.RandomMoveCount = RandomMoveCount;
	LastEpisodeResult = EpisodeResult;
	ensureMsgf(AcceptedActions == CompletedActions, TEXT("Bot agent lost an accepted action"));
	ensureMsgf(FMath::IsNearlyEqual(TransitionReward + EpisodeResult.UnassignedReward, EpisodeResult.TotalReward, KINDA_SMALL_NUMBER),
		TEXT("Bot agent transition rewards do not match episode reward"));
	UE_LOG(LogTemp, Display,
		TEXT("[BotAgent] Episode run=%d pair=%d id=%d reason=%s actions=%d/%d transitionReward=%.4f unassignedReward=%.4f totalReward=%.4f"),
		CurrentId.Agent.RunId, CurrentId.Agent.PairIndex, CurrentId.EpisodeId,
		*UEnum::GetValueAsString(Reason), CompletedActions, AcceptedActions,
		TransitionReward, EpisodeResult.UnassignedReward, EpisodeResult.TotalReward);
	Backend->OnEpisodeCompleted(EpisodeResult);
	OnEpisodeCompleted.Broadcast(EpisodeResult);
	Backend = nullptr;
	return true;
}
