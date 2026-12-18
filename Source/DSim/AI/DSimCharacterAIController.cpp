// Fill out your copyright notice in the Description page of Project Settings.

#include "DSim/AI/DSimCharacterAIController.h"

#include "DSim/Character/DSimCharacter.h"

#include "BehaviorTree/BehaviorTree.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "DSim/Actors/DSimGoalActor.h"
#include "DSim/Actors/SphereActor.h"
#include "DSim/AI/ML/DSimReinforcementLearningComp.h"
#include "DSim/Character/Drone/DSimDronePawn.h"
#include "DSim/Game/DSimGameMode.h"
#include "DSim/Libraries/DSimBlueprintFunctionLibrary.h"
#include "Kismet/GameplayStatics.h"
#include "Navigation/PathFollowingComponent.h"
#include "NavigationSystem.h"
#include "NavigationData.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

namespace
{
bool DSimTraceNavigation()
{
	return FParse::Param(FCommandLine::Get(), TEXT("DSimTraceNavigation"));
}
}

FPathFollowingRequestResult ADSimCharacterAIController::MoveTo(const FAIMoveRequest& MoveRequest, FNavPathSharedPtr* OutPath)
{
	if (DSimTraceNavigation())
	{
		UE_LOG(LogTemp, Display, TEXT("[NavEvent] phase=request frame=%llu world=%.9f controller=%s pawn=%s location=%s goal=%s acceptance=%.6f pathfinding=%d project_goal=%d"),
			static_cast<uint64>(GFrameCounter), GetWorld() ? GetWorld()->GetTimeSeconds() : -1.0,
			*GetNameSafe(this), *GetNameSafe(GetPawn()), GetPawn() ? *GetPawn()->GetActorLocation().ToString() : TEXT("none"),
			*MoveRequest.GetGoalLocation().ToString(), MoveRequest.GetAcceptanceRadius(),
			MoveRequest.IsUsingPathfinding() ? 1 : 0, MoveRequest.IsProjectingGoal() ? 1 : 0);
	}
	const FPathFollowingRequestResult Result = Super::MoveTo(MoveRequest, OutPath);
	if (DSimTraceNavigation())
	{
		const UPathFollowingComponent* Following = GetPathFollowingComponent();
		const FNavPathSharedPtr Path = Following ? Following->GetPath() : nullptr;
		const UNavigationSystemV1* Navigation = UNavigationSystemV1::GetCurrent(GetWorld());
		const ANavigationData* NavData = Navigation ? Navigation->GetDefaultNavDataInstance() : nullptr;
		UE_LOG(LogTemp, Display, TEXT("[NavEvent] phase=request_result frame=%llu world=%.9f controller=%s code=%d request=%u status=%d path_valid=%d partial=%d points=%d nav_data=%s nav_available=%d"),
			static_cast<uint64>(GFrameCounter), GetWorld() ? GetWorld()->GetTimeSeconds() : -1.0,
			*GetNameSafe(this), static_cast<int32>(Result.Code), Result.MoveId.GetID(),
			Following ? static_cast<int32>(Following->GetStatus()) : -1,
			Path.IsValid() && Path->IsValid() ? 1 : 0,
			Path.IsValid() && Path->IsPartial() ? 1 : 0,
			Path.IsValid() ? Path->GetPathPoints().Num() : 0,
			*GetNameSafe(NavData), NavData ? 1 : 0);
	}
	return Result;
}

void ADSimCharacterAIController::OnMoveCompleted(FAIRequestID RequestID, const FPathFollowingResult& Result)
{
	if (DSimTraceNavigation())
	{
		UE_LOG(LogTemp, Display, TEXT("[NavEvent] phase=completed frame=%llu world=%.9f controller=%s request=%u code=%d flags=%u pawn_location=%s"),
			static_cast<uint64>(GFrameCounter), GetWorld() ? GetWorld()->GetTimeSeconds() : -1.0,
			*GetNameSafe(this), RequestID.GetID(), static_cast<int32>(Result.Code), static_cast<uint32>(Result.Flags),
			GetPawn() ? *GetPawn()->GetActorLocation().ToString() : TEXT("none"));
	}
	Super::OnMoveCompleted(RequestID, Result);
}

void ADSimCharacterAIController::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!DSimTraceNavigation()) return;
	const UPathFollowingComponent* Following = GetPathFollowingComponent();
	if (!Following) return;
	const int32 Status = static_cast<int32>(Following->GetStatus());
	const uint32 Request = Following->GetCurrentRequestId().GetID();
	if (Status == LastNavTraceStatus && Request == LastNavTraceRequest) return;
	LastNavTraceStatus = Status;
	LastNavTraceRequest = Request;
	const FNavPathSharedPtr Path = Following->GetPath();
	UE_LOG(LogTemp, Display, TEXT("[NavEvent] phase=status frame=%llu world=%.9f controller=%s request=%u status=%d path_valid=%d partial=%d points=%d acceptance=%.6f"),
		static_cast<uint64>(GFrameCounter), GetWorld() ? GetWorld()->GetTimeSeconds() : -1.0,
		*GetNameSafe(this), Request, Status, Path.IsValid() && Path->IsValid() ? 1 : 0,
		Path.IsValid() && Path->IsPartial() ? 1 : 0, Path.IsValid() ? Path->GetPathPoints().Num() : 0,
		Following->GetAcceptanceRadius());
}


ADSimCharacterAIController::ADSimCharacterAIController()
{
	RLComp = CreateDefaultSubobject<UDSimReinforcementLearningComp>("PPO");
}

void ADSimCharacterAIController::SetupDroneActor()
{
	TArray<AActor*> ResultActor;

	UGameplayStatics::GetAllActorsOfClassWithTag(this, ADSimDronePawn::StaticClass(), CharacterRef->BotEnvironmentTag,
	                                             ResultActor);
	if (ResultActor.IsEmpty())
	{
		return;
	}

	GetBlackboardComponent()->SetValueAsObject(AIBlackboardKeys::DroneActor, ResultActor[0]);
}

void ADSimCharacterAIController::OnDeath()
{
	GetWorldTimerManager().ClearTimer(LocationUpdateTimer);

	UBehaviorTreeComponent* BTComp = Cast<UBehaviorTreeComponent>(GetBrainComponent());
	if (BTComp)
	{
		BTComp->StopTree(EBTStopMode::Safe); // or EBTStopMode::Immediate
	}
}

void ADSimCharacterAIController::StopEpisodeLogic()
{
	StopMovement();

	if (UBrainComponent* Brain = GetBrainComponent())
	{
		Brain->StopLogic(TEXT("Episode finished"));
	}
}

void ADSimCharacterAIController::StartEpisodeLogic()
{
	if (UBrainComponent* Brain = GetBrainComponent())
	{
		Brain->RestartLogic();
	}
}

void ADSimCharacterAIController::BeginPlay()
{
	Super::BeginPlay();

	ADSimGameMode* GameMode = Cast<ADSimGameMode>(UGameplayStatics::GetGameMode(GetWorld()));
	if (IsValid(GameMode))
	{
		GameMode->BotsInTheLevel.Add(this);
		GameMode->OnStopAllCharacters.AddDynamic(this, &ADSimCharacterAIController::OnDeath);
		GameMode->OnNeedToDrawDebugSpheres.AddDynamic(
			this, &ADSimCharacterAIController::DrawLocations);
	}

	GetWorldTimerManager().SetTimer(LocationUpdateTimer, [this]()
	{
		if (!IsValid(CharacterRef))
		{
			return;
		}
		Locations.Add(CharacterRef->GetActorLocation());
		FVector AdjustedPoint = FVector(
			CharacterRef->GetActorLocation().X,
			CharacterRef->GetActorLocation().Y,
			CharacterRef->GetActorLocation().Z
		);

		FActorSpawnParameters Params;
		Params.Owner = GetOwner();
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

		// GetWorld()->SpawnActor<ASphereActor>(
		//   SphereMarkerClass,
		//   AdjustedPoint,
		//   FRotator::ZeroRotator,
		//   Params
		// );
	}, 0.5f, true);
}

void ADSimCharacterAIController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimQuantizeNavBlockDetection")))
	{
		// Engine default: 10 cm, 0.5 s, 10 samples. Its strict GameTime >
		// LastSampleTime + Interval comparison falls on different 60 Hz ticks
		// for paced and uncapped fixed clocks. Retain block detection, placing
		// its nominal 0.5 s deadline just inside the same simulation tick.
		if (UPathFollowingComponent* Following = GetPathFollowingComponent())
		{
			Following->SetBlockDetection(10.0f, 0.5f - 0.0001f, 10);
		}
	}

	CharacterRef = Cast<ADSimCharacter>(InPawn);

	if (IsValid(BehaviorTreeComponent) && IsValid(BlackboardComponent))
	{
		RunBehaviorTree(BehaviorTreeComponent);
	}

	SetupDroneActor();

	TArray<AActor*> Goals;
	UGameplayStatics::GetAllActorsOfClassWithTag(this, ADSimGoalActor::StaticClass(), CharacterRef->BotEnvironmentTag,
	                                             Goals);
	
	if (!Goals.IsEmpty())
	{
		const FVector GoalPosition = Goals[0]->GetActorLocation();
		GetBlackboardComponent()->SetValueAsVector(AIBlackboardKeys::GoalLocation, GoalPosition);

		if (IsValid(RLComp))
		{
			RLComp->SetGoalPosition(GoalPosition);
		}
	}

	if (IsValid(RLComp))
	{
		RLComp->InitComponentData();
	}
}

void ADSimCharacterAIController::DrawLocations()
{
	UDSimBlueprintFunctionLibrary::DrawMovementPathInTheLevel(GetWorld(), Locations, FColor::Yellow, 100.0f, 20);
}
