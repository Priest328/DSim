// Fill out your copyright notice in the Description page of Project Settings.

#include "BTTaskNode_GetForwardGoalDisLoc.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "AIController.h"
#include "DSim/AI/DSimCharacterAIController.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "NavigationPath.h"
#include "NavigationSystem.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

UBTTaskNode_GetForwardGoalDisLoc::UBTTaskNode_GetForwardGoalDisLoc()
{
	NodeName = "Get Forward Goal Location";
}

EBTNodeResult::Type UBTTaskNode_GetForwardGoalDisLoc::ExecuteTask(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory)
{
	UBlackboardComponent* BlackboardComp = OwnerComp.GetBlackboardComponent();
	if (!BlackboardComp)
		return EBTNodeResult::Failed;

	AAIController* AIController = OwnerComp.GetAIOwner();
	APawn* AIPawn = AIController ? AIController->GetPawn() : nullptr;
	if (!AIPawn)
		return EBTNodeResult::Failed;

	const FVector AIPos = AIPawn->GetActorLocation();
	const FVector GoalPos = BlackboardComp->GetValueAsVector(AIBlackboardKeys::GoalLocation);
	const UDSimBotAgentComponent* Agent = AIPawn->FindComponentByClass<UDSimBotAgentComponent>();
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimReachableLocalGoalV2")) && Agent && Agent->IsEpisodeActive())
	{
		UNavigationSystemV1* Nav = UNavigationSystemV1::GetCurrent(AIPawn->GetWorld());
		UNavigationPath* FullPath = Nav ? UNavigationSystemV1::FindPathToLocationSynchronously(
			AIPawn->GetWorld(), AIPos, GoalPos) : nullptr;
		if (FullPath && FullPath->IsValid() && !FullPath->IsPartial())
		{
			const TArray<FVector>& Points = FullPath->PathPoints;
			float Remaining = ForwardDistance;
			FVector Previous = AIPos;
			FVector Candidate = GoalPos;
			for (int32 Index = 1; Index < Points.Num(); ++Index)
			{
				const FVector Next = Points[Index];
				const float Segment = FVector::Dist2D(Previous, Next);
				if (Segment >= Remaining && Segment > KINDA_SMALL_NUMBER)
				{
					Candidate = FMath::Lerp(Previous, Next, Remaining / Segment);
					break;
				}
				Remaining -= Segment;
				Previous = Next;
			}
			FNavLocation Projected;
			if (Nav->ProjectPointToNavigation(Candidate, Projected, FVector(75, 75, 300)) &&
				FVector::Dist2D(Candidate, Projected.Location) <= 75.f)
			{
				const FVector Target(Projected.Location.X, Projected.Location.Y, AIPos.Z);
				const FVector Waist = Target + FVector(0, 0, 40.f);
				if (!AIPawn->GetWorld()->OverlapBlockingTestByChannel(Waist, FQuat::Identity, ECC_WorldStatic,
					FCollisionShape::MakeSphere(20.f)))
				{
					UNavigationPath* LocalPath = UNavigationSystemV1::FindPathToLocationSynchronously(
						AIPawn->GetWorld(), AIPos, Projected.Location);
					if (LocalPath && LocalPath->IsValid() && !LocalPath->IsPartial())
					{
						BlackboardComp->SetValueAsVector(AIBlackboardKeys::MoveLocation, Target);
						UE_LOG(LogTemp, Display, TEXT("[ReachableLocalGoalV2] accepted from=%s target=%s final=%s path_points=%d"),
							*AIPos.ToString(), *Target.ToString(), *GoalPos.ToString(), Points.Num());
						return EBTNodeResult::Succeeded;
					}
				}
			}
		}
		UE_LOG(LogTemp, Warning, TEXT("[ReachableLocalGoalV2] rejected from=%s final=%s full_path=%d partial=%d"),
			*AIPos.ToString(), *GoalPos.ToString(), FullPath && FullPath->IsValid() ? 1 : 0,
			FullPath && FullPath->IsPartial() ? 1 : 0);
		return EBTNodeResult::Failed;
	}

	const FVector Direction = (GoalPos - AIPos).GetSafeNormal();
	const FVector ForwardTarget = AIPos + Direction * ForwardDistance;

	BlackboardComp->SetValueAsVector(AIBlackboardKeys::MoveLocation, ForwardTarget);

	return EBTNodeResult::Succeeded;
}
