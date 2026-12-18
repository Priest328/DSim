// Fill out your copyright notice in the Description page of Project Settings.

#include "DSim/AI/Services/BTService_SelectPPOAction.h"

#include "AIController.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "DSim/AI/DSimCharacterAIController.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/AI/Training/DSimSimulationManager.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/Libraries/DSimBlueprintFunctionLibrary.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

UBTService_SelectPPOAction::UBTService_SelectPPOAction()
{
	bNotifyBecomeRelevant = true;
	bNotifyTick = true;
	NodeName = "Select Bot Training Action";
}

void UBTService_SelectPPOAction::ScheduleNextTick(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory)
{
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDeterministicBTService")))
	{
		// Avoid an exact 0.5 s / 30-frame tie: paced and uncapped UE paths
		// represent 1/60 s with slightly different floats. Both still tick
		// on the same simulation frame at 60 Hz.
		SetNextTickTime(NodeMemory, FMath::Max(0.0f, Interval - 0.0001f));
		return;
	}
	Super::ScheduleNextTick(OwnerComp, NodeMemory);
}

void UBTService_SelectPPOAction::TickNode(
	UBehaviorTreeComponent& OwnerComp,
	uint8* NodeMemory,
	float DeltaSeconds
)
{
	Super::TickNode(OwnerComp, NodeMemory, DeltaSeconds);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimTraceNavigation")))
	{
		const UWorld* World = OwnerComp.GetWorld();
		UE_LOG(LogTemp, Display, TEXT("[NavEvent] phase=bt_service_tick frame=%llu world=%.9f controller=%s interval=%.6f delta=%.9f"),
			static_cast<uint64>(GFrameCounter), World ? World->GetTimeSeconds() : -1.0,
			*GetNameSafe(OwnerComp.GetAIOwner()), Interval, DeltaSeconds);
	}

	ADSimCharacterAIController* AICon = Cast<ADSimCharacterAIController>(OwnerComp.GetAIOwner());
	if (!IsValid(AICon))
	{
		return;
	}

	ADSimCharacter* Bot = Cast<ADSimCharacter>(AICon->GetPawn());
	if (!IsValid(Bot))
	{
		return;
	}

	UBlackboardComponent* BB = OwnerComp.GetBlackboardComponent();
	if (!IsValid(BB))
	{
		return;
	}

	const FVector Goal = BB->GetValueAsVector(AIBlackboardKeys::GoalLocation);
	if (UDSimBotAgentComponent* Agent = Bot->FindComponentByClass<UDSimBotAgentComponent>();
		Agent && Agent->IsEpisodeActive())
	{
		if (!Goal.IsNearlyZero()) Agent->SetGoalPosition(Goal);
		if (Agent->UsesAsynchronousPolicy()) AICon->StopMovement();
		Agent->CompleteTransition();
		FDSimAction Selected;
		if (!Agent->RequestAction(Selected))
		{
			if (FParse::Param(FCommandLine::Get(), TEXT("DSimSharedQLearner")))
			{
				const ADSimSimulationManager* Manager = UDSimBlueprintFunctionLibrary::GetSimulationManager(Bot);
				const bool bBarrierWaiting = Manager && Manager->IsSynchronizedBarrierWaiting(Agent->GetPairIndex());
				const bool bFinalActionBudget = Manager && Manager->WouldSynchronizedActionReachBudget(Agent->GetPairIndex(), 1);
				if (bBarrierWaiting || !bFinalActionBudget)
				{
				const FVector VelocityBeforeStop = Bot->GetVelocity();
				// BT service completion is the learning decision boundary. A
				// rejected follow-up decision must not leave the old MoveTo running
				// after its transition has entered a synchronization barrier.
				AICon->StopMovement();
					if (UCharacterMovementComponent* Movement = Bot->GetCharacterMovement())
						Movement->StopMovementImmediately();
				BB->SetValueAsEnum(AIBlackboardKeys::CurrentBotAction, static_cast<uint8>(EBotAction::None));
				UE_LOG(LogTemp, Display, TEXT("[SharedQBoundary] pair=%d step=%d phase=stop_at_barrier velocity_before=%s velocity_after=%s"),
					Agent->GetPairIndex(), Agent->GetNextStepIndex(), *VelocityBeforeStop.ToString(), *Bot->GetVelocity().ToString());
				}
			}
			if (Agent->UsesAsynchronousPolicy())
			{
				BB->SetValueAsEnum(AIBlackboardKeys::CurrentBotAction, static_cast<uint8>(EBotAction::None));
				Agent->SetDecisionPaused(true);
				Agent->SetBrainPaused(true);
			}
			return;
		}
		BB->SetValueAsEnum(AIBlackboardKeys::CurrentBotAction, static_cast<uint8>(Selected.DiscreteAction));
		if (Agent->UsesAsynchronousPolicy()) Agent->SetDecisionPaused(false);
		return;
	}

	UDSimBotTrainingAlgorithmComponent* Algorithm =
		Bot->FindComponentByClass<UDSimBotTrainingAlgorithmComponent>();

	if (!IsValid(Algorithm))
	{
		Algorithm = AICon->FindComponentByClass<UDSimBotTrainingAlgorithmComponent>();
	}

	if (!IsValid(Algorithm))
	{
		return;
	}

	if (!Goal.IsNearlyZero())
	{
		Algorithm->SetGoalPosition(Goal);
	}

	const EBotAction Action = Algorithm->RequestTrainingAction();
	Algorithm->RecordSelectedAction(Action);

	BB->SetValueAsEnum(AIBlackboardKeys::CurrentBotAction, static_cast<uint8>(Action));
}
