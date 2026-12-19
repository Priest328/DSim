// Fill out your copyright notice in the Description page of Project Settings.


#include "DSim/AI/BTTasks/BTTask_FindNearestCover.h"

#include "BehaviorTree/BlackboardComponent.h"
#include "Components/SphereComponent.h"
#include "DSim/Actors/DSimCoverActor.h"
#include "DSim/AI/DSimCharacterAIController.h"
#include "DSim/AI/ML/DSimReinforcementLearningComp.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/Character/DSimCharacter.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "NavigationSystem.h"
#include "NavigationPath.h"

EBTNodeResult::Type UBTTask_FindNearestCover::ExecuteTask(UBehaviorTreeComponent& OwnerComp, uint8* NodeMemory)
{
	AAIController* AICon = OwnerComp.GetAIOwner();
	ADSimCharacter* Bot = Cast<ADSimCharacter>(AICon->GetPawn());
	if (!Bot || !Bot->CoverDetectionSphere) return EBTNodeResult::Failed;
	const UDSimBotAgentComponent* AuditAgent = Bot->FindComponentByClass<UDSimBotAgentComponent>();
	const bool bAudit = FParse::Param(FCommandLine::Get(), TEXT("DSimCoverAudit")) &&
		AuditAgent && AuditAgent->IsEpisodeActive();
	if (AuditAgent && AuditAgent->IsEpisodeActive() && AuditAgent->UsesStableCover())
	{
		const ADSimCoverActor* Target = AuditAgent->GetCoverTarget();
		if (!IsValid(Target)) return EBTNodeResult::Failed;
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalCoverPointV2")))
		{
			const AActor* Drone = Cast<AActor>(OwnerComp.GetBlackboardComponent()->GetValueAsObject(AIBlackboardKeys::DroneActor));
			const FVector Away = IsValid(Drone)
				? (Target->GetActorLocation() - Drone->GetActorLocation()).GetSafeNormal2D() : FVector::ZeroVector;
			const FVector Candidate = Target->GetActorLocation() + Away * 300.f;
			UNavigationSystemV1* Nav = UNavigationSystemV1::GetCurrent(Bot->GetWorld());
			FNavLocation Projected;
			UNavigationPath* Path = Nav && !Away.IsNearlyZero() && Nav->ProjectPointToNavigation(Candidate, Projected, FVector(100, 100, 300))
				? UNavigationSystemV1::FindPathToLocationSynchronously(Bot->GetWorld(), Bot->GetActorLocation(), Projected.Location) : nullptr;
			if (!Path || !Path->IsValid() || Path->IsPartial() || FVector::Dist2D(Candidate, Projected.Location) > 75.f)
			{
				UE_LOG(LogTemp, Warning, TEXT("[TacticalCoverPoint] rejected cover=%s candidate=%s projected=%s path_valid=%d partial=%d"),
					*GetNameSafe(Target), *Candidate.ToString(), *Projected.Location.ToString(), Path && Path->IsValid() ? 1 : 0,
					Path && Path->IsPartial() ? 1 : 0);
				return EBTNodeResult::Failed;
			}
			FHitResult Hit;
			FCollisionQueryParams Query(SCENE_QUERY_STAT(DSimTacticalCoverPoint), false);
			Query.bTraceComplex = false;
			Query.AddIgnoredActor(Drone);
			const FVector Eye = IsValid(Drone) ? Drone->GetActorLocation() : FVector::ZeroVector;
			const FVector ProtectedPoint(Projected.Location.X, Projected.Location.Y, Bot->GetActorLocation().Z);
			Bot->GetWorld()->LineTraceSingleByChannel(Hit, Eye, ProtectedPoint, ECC_Visibility, Query);
			if (Hit.GetActor() != Target)
			{
				UE_LOG(LogTemp, Warning, TEXT("[TacticalCoverPoint] rejected visibility cover=%s hit=%s component=%s"),
					*GetNameSafe(Target), *GetNameSafe(Hit.GetActor()), *GetNameSafe(Hit.GetComponent()));
				return EBTNodeResult::Failed;
			}
			OwnerComp.GetBlackboardComponent()->SetValueAsVector(AIBlackboardKeys::NearestCover, ProtectedPoint);
			UE_LOG(LogTemp, Display, TEXT("[TacticalCoverPoint] accepted cover=%s point=%s path_points=%d hit=%s"),
				*GetNameSafe(Target), *ProtectedPoint.ToString(), Path->PathPoints.Num(), *GetNameSafe(Hit.GetComponent()));
			return EBTNodeResult::Succeeded;
		}
		OwnerComp.GetBlackboardComponent()->SetValueAsVector(AIBlackboardKeys::NearestCover,
			FVector(Target->GetActorLocation().X, Target->GetActorLocation().Y, 70.0f));
		return EBTNodeResult::Succeeded;
	}

	TArray<AActor*> Covers;
	Bot->CoverDetectionSphere->GetOverlappingActors(Covers, ADSimCoverActor::StaticClass());

	if (Covers.Num() == 0)
	{
		if (bAudit)
			UE_LOG(LogTemp, Display, TEXT("[CoverDecision] no overlapping cover bot=%s location=%s"),
				*GetNameSafe(Bot), *Bot->GetActorLocation().ToString());
		if (UDSimBotAgentComponent* Agent = Bot->FindComponentByClass<UDSimBotAgentComponent>();
			Agent && Agent->IsEpisodeActive())
		{
			if (!Agent->UsesRewardSchemaV2()) Agent->AddReward(-0.1f);
		}
		else if (ADSimCharacterAIController* Controller = Cast<ADSimCharacterAIController>(AICon))
		{
			if (IsValid(Controller->RLComp)) Controller->RLComp->ApplyReward(-0.1f, false);
		}
		return EBTNodeResult::Failed;
	}

	const FVector BotLocation = Bot->GetActorLocation();
	const FVector Goal = OwnerComp.GetBlackboardComponent()->GetValueAsVector(AIBlackboardKeys::GoalLocation);

	// Step 1: Find closest cover to bot
	AActor* BestCover = nullptr;
	float ClosestDistance = FLT_MAX;

	for (AActor* Cover : Covers)
	{
		const float DistanceToBot = FVector::Dist(BotLocation, Cover->GetActorLocation());
		if (DistanceToBot < ClosestDistance)
		{
			ClosestDistance = DistanceToBot;
			BestCover = Cover;
		}
	}

	if (!BestCover)
	{
		return EBTNodeResult::Failed;
	}

	const FVector BestCoverLoc = BestCover->GetActorLocation();
	const float BestCoverToGoal = FVector::Dist(BestCoverLoc, Goal);

	// Step 2: Look for better cover closer to goal but further from bot
	for (AActor* Cover : Covers)
	{
		if (Cover == BestCover) continue;

		const FVector CoverLoc = Cover->GetActorLocation();
		const float DistanceToBot = FVector::Dist(BotLocation, CoverLoc);
		const float DistanceToGoal = FVector::Dist(CoverLoc, Goal);

		// Accept only covers further from bot than BestCover but closer to goal
		if (DistanceToBot > ClosestDistance && DistanceToGoal < BestCoverToGoal)
		{
			BestCover = Cover;
			ClosestDistance = DistanceToBot; // update for additional comparisons if needed
		}
	}

	OwnerComp.GetBlackboardComponent()->SetValueAsVector(AIBlackboardKeys::NearestCover, FVector(BestCover->GetActorLocation().X, BestCover->GetActorLocation().Y, 70.f));
	if (bAudit)
	{
		const AActor* Drone = Cast<AActor>(OwnerComp.GetBlackboardComponent()->GetValueAsObject(AIBlackboardKeys::DroneActor));
		UE_LOG(LogTemp, Display, TEXT("[CoverDecision] bot=%s cover=%s bot_location=%s cover_location=%s distance_to_cover=%.1f distance_to_drone=%.1f"),
			*GetNameSafe(Bot), *GetNameSafe(BestCover), *BotLocation.ToString(), *BestCover->GetActorLocation().ToString(),
			FVector::Dist2D(BotLocation, BestCover->GetActorLocation()),
			IsValid(Drone) ? FVector::Dist2D(BotLocation, Drone->GetActorLocation()) : -1.0f);
	}
	return EBTNodeResult::Succeeded;
}
