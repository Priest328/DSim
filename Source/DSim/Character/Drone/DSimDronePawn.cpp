// Fill out your copyright notice in the Description page of Project Settings.

#include "DSim/Character/Drone/DSimDronePawn.h"

#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/BoxComponent.h"
#include "Components/SphereComponent.h"
#include "DSim/Actors/SphereActor.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.h"
#include "DSim/Character/Drone/DSimAttackDivePrediction.h"
#include "DSim/Character/Drone/Components/DSimDronePerceptionComponent.h"
#include "DSim/Character/Drone/Components/DSimDroneTelemetryComponent.h"
#include "DSim/Game/DSimGameMode.h"
#include "DSim/Libraries/DSimBlueprintFunctionLibrary.h"
#include "DSim/Player/DSimDroneController.h"
#include "GameFramework/FloatingPawnMovement.h"
#include "GameFramework/SpringArmComponent.h"
#include "Components/StateTreeComponent.h"
#include "DSim/AI/Training/DSimSimulationManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

ADSimDronePawn::ADSimDronePawn()
{
	BoxComponent = CreateDefaultSubobject<UBoxComponent>("CollisionComp");
	MeshComponent = CreateDefaultSubobject<UStaticMeshComponent>("MeshComp");
	FloatingComponent = CreateDefaultSubobject<UFloatingPawnMovement>("MovementComp");
	SpringArmComponent = CreateDefaultSubobject<USpringArmComponent>("SpringArmComponent");
	CameraComponent = CreateDefaultSubobject<UCameraComponent>("CameraComp");
	ExplodeSphereComponent = CreateDefaultSubobject<USphereComponent>("SphereComp");

	StateTreeComponent = CreateDefaultSubobject<UStateTreeComponent>("DroneStateTreeComp");
	DronePerceptionComponent = CreateDefaultSubobject<UDSimDronePerceptionComponent>("DronePerceptionComp");
	DroneFlightNavigationComponent = CreateDefaultSubobject<UDSimDroneFlightNavigationComponent>(
		"DroneFlightNavigationComp");
	DroneTelemetryComponent = CreateDefaultSubobject<UDSimDroneTelemetryComponent>("DroneTelemetryComp");

	SetRootComponent(BoxComponent);

	MeshComponent->SetupAttachment(GetRootComponent());
	SpringArmComponent->SetupAttachment(BoxComponent);
	CameraComponent->SetupAttachment(SpringArmComponent);

	ExplodeSphereComponent->SetupAttachment(GetRootComponent());
	ExplodeSphereComponent->SetSphereRadius(1000.0f);

	BoxComponent->SetSimulatePhysics(false);
	BoxComponent->SetEnableGravity(false);
	BoxComponent->SetNotifyRigidBodyCollision(true);

	PrimaryActorTick.bCanEverTick = true;
}

void ADSimDronePawn::PreInitializeComponents()
{
	// StateTreeComponent defaults to auto-starting in its BeginPlay, before
	// SimulationManager assigns the pair target and starts the episode. A drone
	// without a target cannot select a target-dependent initial state. Opt-in
	// physical/shared-Q runs also let the manager start only participating drones.
	if (IsValid(StateTreeComponent) &&
		(!IsValid(TargetBotActor) || FParse::Param(FCommandLine::Get(), TEXT("DSimSharedQLearner")) ||
		 FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision"))))
	{
		StateTreeComponent->SetStartLogicAutomatically(false);
		UE_LOG(LogTemp, Display, TEXT("[DroneStateTreeStartup] drone=%s auto_start=0 target=%s"),
			*GetNameSafe(this), *GetNameSafe(TargetBotActor));
	}
	Super::PreInitializeComponents();
}

void ADSimDronePawn::BeginPlay()
{
	Super::BeginPlay();
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))
	{
		// Opt-in: the Blueprint root overlaps WorldStatic, so its swept actor movement cannot block a wall.
		BoxComponent->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
		BoxComponent->SetCollisionResponseToChannel(ECC_WorldStatic, ECR_Block);
		UE_LOG(LogTemp, Display, TEXT("[DronePhysicalCollision] drone=%s actor_scale=%s root_scale=%s root_unscaled_extent=%s root_extent=%s world_static=%d mesh_scale=%s mesh_extent=%s explosion_radius=%.3f attack_range=%.3f"),
			*GetNameSafe(this),
			*GetActorScale3D().ToString(), *BoxComponent->GetComponentScale().ToString(),
			*BoxComponent->GetUnscaledBoxExtent().ToString(), *BoxComponent->GetScaledBoxExtent().ToString(),
			static_cast<int32>(BoxComponent->GetCollisionResponseToChannel(ECC_WorldStatic)),
			*MeshComponent->GetComponentScale().ToString(), *MeshComponent->Bounds.BoxExtent.ToString(),
			ExplodeSphereComponent->GetScaledSphereRadius(), AttackRange);
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDroneNavAudit")))
		UE_LOG(LogTemp, Display, TEXT("[DroneSpawnCollision] drone=%s box_extent=%s collision_object_type=%d location=%s"),
			*GetNameSafe(this), *BoxComponent->GetScaledBoxExtent().ToString(),
			static_cast<int32>(BoxComponent->GetCollisionObjectType()), *GetActorLocation().ToString());

	BoxComponent->OnComponentHit.AddDynamic(this, &ADSimDronePawn::OnDroneHit);
	BoxComponent->OnComponentBeginOverlap.AddDynamic(this, &ADSimDronePawn::OnDroneOverlapped);

	if (IsValid(DronePerceptionComponent))
	{
		DronePerceptionComponent->SetTargetBot(TargetBotActor);
	}

	ADSimGameMode* GameMode = Cast<ADSimGameMode>(UGameplayStatics::GetGameMode(GetWorld()));
	if (IsValid(GameMode))
	{
		GameMode->OnStopAllCharacters.AddDynamic(this, &ADSimDronePawn::StopLogic);
		GameMode->OnNeedToDrawDebugSpheres.AddDynamic(this, &ADSimDronePawn::DrawLocations);
	}

	GetWorldTimerManager().SetTimer(LocationUpdateTimer, [this]()
	{
		Locations.Add(GetActorLocation());

		if (!SphereMarkerClass)
		{
			return;
		}

		const FVector AdjustedPoint = GetActorLocation();

		FActorSpawnParameters Params;
		Params.Owner = GetOwner();
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

		GetWorld()->SpawnActor<ASphereActor>(
			SphereMarkerClass,
			AdjustedPoint,
			FRotator::ZeroRotator,
			Params
		);
	}, 0.5f, true);
}

void ADSimDronePawn::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);

	if (bSmoothStabilization)
	{
		PitchInput = FMath::FInterpTo(PitchInput, 0.f, DeltaTime, InputReturnSpeed);
		RollInput = FMath::FInterpTo(RollInput, 0.f, DeltaTime, InputReturnSpeed);
		YawInput = FMath::FInterpTo(YawInput, 0.f, DeltaTime, InputReturnSpeed);
		ThrottleInput = FMath::FInterpTo(ThrottleInput, 0.f, DeltaTime, InputReturnSpeed);
	}

	if (DroneControlMode == EDroneControlMode::HumanControlled)
	{
		HandleMovementFromInput(DeltaTime);
	}
}

void ADSimDronePawn::SetTargetBot(AActor* InTargetBot)
{
	TargetBotActor = InTargetBot;

	if (IsValid(DronePerceptionComponent))
	{
		DronePerceptionComponent->SetTargetBot(InTargetBot);
	}
}

void ADSimDronePawn::SetDroneControlMode(EDroneControlMode NewMode)
{
	DroneControlMode = NewMode;

	if (DroneControlMode == EDroneControlMode::HumanControlled)
	{
		SetAutopilotState(EDroneAutopilotState::Idle);
		CurrentAutopilotVelocity = FVector::ZeroVector;
	}
	else
	{
		SetAutopilotState(EDroneAutopilotState::AcquireTarget);
	}
}

void ADSimDronePawn::SetAutopilotState(EDroneAutopilotState NewState)
{
	AutopilotState = NewState;
}

void ADSimDronePawn::SetDesiredFlightTarget(const FVector& NewTarget)
{
	DesiredFlightTarget = NewTarget;
}

void ADSimDronePawn::SetSafeFlightTarget(const FVector& NewTarget)
{
	SafeFlightTarget = NewTarget;
}

bool ADSimDronePawn::IsAutopilotEnabled() const
{
	return DroneControlMode != EDroneControlMode::HumanControlled
		&& AutopilotState != EDroneAutopilotState::Stopped;
}

bool ADSimDronePawn::HasValidTargetBot() const
{
	return IsValid(TargetBotActor);
}

bool ADSimDronePawn::HasPhysicalLineOfSightToBot() const
{
	if (!IsValid(TargetBotActor) || !GetWorld()) return false;
	FCollisionQueryParams Params;
	Params.AddIgnoredActor(this);
	FHitResult Hit;
	return !GetWorld()->LineTraceSingleByChannel(Hit, GetActorLocation(),
		TargetBotActor->GetActorLocation(), ECC_Visibility, Params) || Hit.GetActor() == TargetBotActor;
}

void ADSimDronePawn::ApplyAutopilotMovement(float DeltaTime)
{
	if (!HasValidTargetBot())
	{
		return;
	}

	FVector TargetToUse = DesiredFlightTarget;

	if (TargetToUse.IsNearlyZero())
	{
		TargetToUse = TargetBotActor->GetActorLocation();
	}

	if (IsValid(DroneFlightNavigationComponent))
	{
		FVector OutSafeTarget = TargetToUse;
		if (DroneFlightNavigationComponent->FindSafeFlightTarget(TargetToUse, OutSafeTarget))
		{
			SafeFlightTarget = OutSafeTarget;
		}
		else
		{
			SafeFlightTarget = OutSafeTarget;
			CurrentAutopilotVelocity = FVector::ZeroVector;
			return;
		}
	}
	else
	{
		SafeFlightTarget = TargetToUse;
	}

	const FVector CurrentLocation = GetActorLocation();
	const FVector Direction = (SafeFlightTarget - CurrentLocation).GetSafeNormal();

	if (Direction.IsNearlyZero())
	{
		return;
	}

	const FVector DesiredVelocity = Direction * AutopilotSpeed;

	CurrentAutopilotVelocity = FMath::VInterpTo(
		CurrentAutopilotVelocity,
		DesiredVelocity,
		DeltaTime,
		AutopilotAccelerationInterpSpeed
	);

	const FVector RequestedDelta = CurrentAutopilotVelocity * DeltaTime;
	const FVector BeforeMove = GetActorLocation();
	FHitResult MovementHit;
	AddActorWorldOffset(RequestedDelta, true, &MovementHit);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDroneCollisionTrace")))
		UE_LOG(LogTemp, Display, TEXT("[DroneMoveTrace] arena=%d frame=%llu world=%.6f mode=%d from=%s requested=%s applied=%s hit=%d penetration=%d actor=%s component=%s normal=%s"),
			ArenaId, static_cast<unsigned long long>(GFrameCounter), GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0,
			static_cast<int32>(AutopilotState), *BeforeMove.ToString(), *RequestedDelta.ToString(),
			*(GetActorLocation() - BeforeMove).ToString(), MovementHit.bBlockingHit ? 1 : 0,
			MovementHit.bStartPenetrating ? 1 : 0, *GetNameSafe(MovementHit.GetActor()),
			*GetNameSafe(MovementHit.GetComponent()), *MovementHit.ImpactNormal.ToString());

	const FRotator TargetRotation = CurrentAutopilotVelocity.Rotation();
	const FRotator NewRotation = FMath::RInterpTo(
		GetActorRotation(),
		TargetRotation,
		DeltaTime,
		AutopilotRotationInterpSpeed
	);

	SetActorRotation(NewRotation);

	const float CurrentTime = GetWorld()->GetTimeSeconds();
	const float DistanceToBot = FVector::Dist(GetActorLocation(), TargetBotActor->GetActorLocation());

	const bool bCanAttack = CurrentTime - LastAttackTime >= AttackCooldown;
	const bool bHasLineOfSight = IsValid(DronePerceptionComponent)
		                             ? DronePerceptionComponent->HasLineOfSightToTarget()
		                             : true;

	if (DistanceToBot <= AttackRange && bHasLineOfSight && bCanAttack)
	{
		LastAttackTime = CurrentTime;

		ADSimCharacter* DSimCharacter = Cast<ADSimCharacter>(TargetBotActor);
		if (IsValid(DSimCharacter))
		{
			if (FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))
			{
				if (HasPhysicalLineOfSightToBot()) DroneExplode(EDroneExplosionSource::AutopilotProximity);
				else UE_LOG(LogTemp, Display, TEXT("[AttackBlocked] drone=%s reason=visibility_autopilot"), *GetNameSafe(this));
				return;
			}
			DSimCharacter->GetOverlappedDamage(100.0f);
			DroneExplode(EDroneExplosionSource::AutopilotProximity);
		}
	}
}

void ADSimDronePawn::OnDroneOverlapped(
	UPrimitiveComponent* OverlappedComponent,
	AActor* OtherActor,
	UPrimitiveComponent* OtherComp,
	int32 OtherBodyIndex,
	bool bFromSweep,
	const FHitResult& SweepResult
)
{
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDroneNavAudit")))
		UE_LOG(LogTemp, Warning, TEXT("[DroneSpawnCollision] arena=%d drone=%s position=%s other=%s other_component=%s hit_component=%s"),
			ArenaId, *GetNameSafe(this), *GetActorLocation().ToString(), *GetNameSafe(OtherActor),
			*GetNameSafe(OtherComp), *GetNameSafe(OverlappedComponent));
	if (!IsValid(OtherActor) || OtherActor == this) return;
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")) && OtherActor != TargetBotActor)
		return; // An intentional overlap is not a physical crash.
	const bool bNewV2Contact = bAttackDiveV2Current && bAttackDiveActive &&
		OtherActor == TargetBotActor && !bPhysicalExplosionProcessed;
	if (bNewV2Contact)
		UE_LOG(LogTemp, Display, TEXT("[AttackContact] drone=%s source=v2_physical_overlap distance_to_bot=%.3f"),
			*GetNameSafe(this), FVector::Dist(GetActorLocation(), OtherActor->GetActorLocation()));
	DroneExplode(bAttackDiveActive && bAttackDiveV2Current ? EDroneExplosionSource::AttackDiveV2 :
		bAttackDiveActive ? EDroneExplosionSource::AttackDiveV1 : EDroneExplosionSource::PassiveBotOverlap);
	if (bNewV2Contact && bPhysicalExplosionProcessed)
	{
		bAttackDiveActive = false;
	}
}

void ADSimDronePawn::DroneExplode(EDroneExplosionSource Source)
{
	if (!ExplodeSphereComponent)
	{
		return;
	}
	const bool bPhysicalCollision = FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision"));
	const bool bV2Experiment = bPhysicalCollision && FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2"));
	const TCHAR* SourceName = Source == EDroneExplosionSource::AttackDiveV2 ? TEXT("AttackDiveV2") :
		Source == EDroneExplosionSource::AttackDiveV1 ? TEXT("AttackDiveV1") :
		Source == EDroneExplosionSource::AutopilotProximity ? TEXT("AutopilotProximity") :
		Source == EDroneExplosionSource::PassiveBotOverlap ? TEXT("PassiveBotOverlap") :
		Source == EDroneExplosionSource::EnvironmentCollision ? TEXT("EnvironmentCollision") : TEXT("Other");

	TArray<AActor*> OverlappingActors;
	
	ExplodeSphereComponent->GetOverlappingActors(OverlappingActors);

	ADSimSimulationManager* SimulationManager = UDSimBlueprintFunctionLibrary::GetSimulationManager(this);
	if (!IsValid(SimulationManager))
	{
		return;
	}
	if (bPhysicalCollision)
	{
		if (bPhysicalExplosionProcessed) return;
	}

	if (!bPhysicalCollision && (OverlappingActors.Num() == 0 || OverlappingActors[0] == this))
	{
		SimulationManager->NotifyDroneCrashed(this);
	}
	bool bTargetDamaged = false;

	for (AActor* Actor : OverlappingActors)
	{
		if (IsValid(Actor) && Actor->Implements<UDroneTargetInterface>())
		{
		if (bPhysicalCollision && (Actor != TargetBotActor || !HasPhysicalLineOfSightToBot()))
		{
			UE_LOG(LogTemp, Display, TEXT("[AttackBlocked] drone=%s target=%s reason=visibility"),
				*GetNameSafe(this), *GetNameSafe(Actor));
			continue;
		}
			bTargetDamaged = true;
			if (bPhysicalCollision) bPhysicalExplosionProcessed = true;
			if (bV2Experiment)
			{
				if (Source == EDroneExplosionSource::AttackDiveV2)
					UE_LOG(LogTemp, Display, TEXT("[AttackHit] drone=%s source=AttackDiveV2 distance_to_bot=%.3f"),
						*GetNameSafe(this), FVector::Dist(GetActorLocation(), Actor->GetActorLocation()));
				UE_LOG(LogTemp, Display, TEXT("[DroneDamageSource] arena=%d source=%s target=%s attack_active=%d world=%.6f distance=%.3f"),
					ArenaId, SourceName, *GetNameSafe(Actor), bAttackDiveActive ? 1 : 0,
					GetWorld() ? GetWorld()->GetTimeSeconds() : 0.f,
					FVector::Dist(GetActorLocation(), Actor->GetActorLocation()));
				UE_LOG(LogTemp, Display, TEXT("[DroneTerminalSource] arena=%d reason=BotKilledByDrone source=%s target=%s"),
					ArenaId, SourceName, *GetNameSafe(Actor));
			}
			Cast<IDroneTargetInterface>(Actor)->GetOverlappedDamage(100.0f);
			// ADSimCharacter::GetOverlappedDamage already notifies the manager.
			// Keep the legacy duplicate notification outside the opt-in V2 mode.
			if (!bV2Experiment || !Cast<ADSimCharacter>(Actor)) SimulationManager->NotifyBotKilled(Actor);
		}
	}
	if (bPhysicalCollision && !bTargetDamaged && bPhysicalBlockingContact)
	{
		UE_LOG(LogTemp, Display, TEXT("[DronePhysicalCrash] arena=%d drone=%s overlaps=%d bot_damaged=0"),
			ArenaId, *GetNameSafe(this), OverlappingActors.Num());
		bPhysicalExplosionProcessed = true;
		if (bV2Experiment)
			UE_LOG(LogTemp, Display, TEXT("[DroneTerminalSource] arena=%d reason=DroneCrashed source=%s actor=%s"),
				ArenaId, SourceName, *GetNameSafe(this));
		SimulationManager->NotifyDroneCrashed(this);
	}
	else if (bPhysicalCollision && !bTargetDamaged)
		UE_LOG(LogTemp, Display, TEXT("[DronePhysicalExplosion] arena=%d no_target=1 no_blocking_contact=1 target_distance=%.3f sphere_radius=%.3f overlap_count=%d"),
			ArenaId, IsValid(TargetBotActor) ? FVector::Dist(GetActorLocation(), TargetBotActor->GetActorLocation()) : -1.0f,
			ExplodeSphereComponent->GetScaledSphereRadius(), OverlappingActors.Num());
}

void ADSimDronePawn::StopLogic()
{
	GetWorldTimerManager().ClearTimer(LocationUpdateTimer);

	SetAutopilotState(EDroneAutopilotState::Stopped);


	if (IsValid(StateTreeComponent))
	{
		StateTreeComponent->StopLogic(TEXT("Game stopped"));
	}

	ADSimDroneController* DroneController = Cast<ADSimDroneController>(GetController());

	FInputModeUIOnly InputMode;
	if (IsValid(DroneController))
	{
		DroneController->bShowMouseCursor = true;
		DroneController->HandleEndPlay();
		DroneController->SetInputMode(InputMode);
	}

	ACameraActor* CameraActor = Cast<ACameraActor>(
		UGameplayStatics::GetActorOfClass(GetWorld(), ACameraActor::StaticClass()));

	if (IsValid(CameraActor) && IsValid(DroneController))
	{
		DroneController->SetViewTarget(CameraActor);
	}
}

void ADSimDronePawn::DrawLocations()
{
	UDSimBlueprintFunctionLibrary::DrawMovementPathInTheLevel(GetWorld(), Locations, FColor::Red, 120.0f, 20);
}

void ADSimDronePawn::OnDroneHit(
	UPrimitiveComponent* HitComponent,
	AActor* OtherActor,
	UPrimitiveComponent* OtherComp,
	FVector NormalImpulse,
	const FHitResult& Hit
)
{
	UE_LOG(LogTemp, Warning, TEXT("Drone hit: %s"), *GetNameSafe(OtherActor));
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))
		UE_LOG(LogTemp, Display, TEXT("[DronePhysicalHit] arena=%d actor=%s component=%s blocking=%d penetration=%d impact=%s normal=%s"),
			ArenaId, *GetNameSafe(OtherActor), *GetNameSafe(OtherComp), Hit.bBlockingHit ? 1 : 0,
			Hit.bStartPenetrating ? 1 : 0, *Hit.ImpactPoint.ToString(), *Hit.ImpactNormal.ToString());

	const bool bPhysicalCollision = FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision"));
	if ((!bPhysicalCollision || Hit.bBlockingHit) && IsValid(OtherActor) && OtherActor->ActorHasTag("Environment"))
	{
		bPhysicalBlockingContact = bPhysicalCollision;
		DroneExplode(EDroneExplosionSource::EnvironmentCollision);
		bPhysicalBlockingContact = false;
	}
}

void ADSimDronePawn::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);

	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (UEnhancedInputLocalPlayerSubsystem* Subsystem =
			ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
		{
			if (DroneMappingContext)
			{
				Subsystem->AddMappingContext(DroneMappingContext, 0);
			}
		}
	}

	if (UEnhancedInputComponent* EnhancedInput = Cast<UEnhancedInputComponent>(PlayerInputComponent))
	{
		if (IA_Throttle)
		{
			EnhancedInput->BindAction(IA_Throttle, ETriggerEvent::Triggered, this, &ADSimDronePawn::HandleThrottle);
			EnhancedInput->BindAction(IA_Throttle, ETriggerEvent::Completed, this, &ADSimDronePawn::ResetThrottle);
		}

		if (IA_Yaw)
		{
			EnhancedInput->BindAction(IA_Yaw, ETriggerEvent::Triggered, this, &ADSimDronePawn::HandleYaw);
			EnhancedInput->BindAction(IA_Yaw, ETriggerEvent::Completed, this, &ADSimDronePawn::ResetYaw);
		}

		if (IA_Pitch)
		{
			EnhancedInput->BindAction(IA_Pitch, ETriggerEvent::Triggered, this, &ADSimDronePawn::HandlePitch);
			EnhancedInput->BindAction(IA_Pitch, ETriggerEvent::Completed, this, &ADSimDronePawn::ResetPitch);
		}

		if (IA_Roll)
		{
			EnhancedInput->BindAction(IA_Roll, ETriggerEvent::Triggered, this, &ADSimDronePawn::HandleRoll);
			EnhancedInput->BindAction(IA_Roll, ETriggerEvent::Completed, this, &ADSimDronePawn::ResetRoll);
		}
	}
}

void ADSimDronePawn::HandleThrottle(const FInputActionValue& Value)
{
	ThrottleInput = Value.Get<float>();
}

void ADSimDronePawn::HandleYaw(const FInputActionValue& Value)
{
	YawInput = Value.Get<float>();
}

void ADSimDronePawn::HandlePitch(const FInputActionValue& Value)
{
	PitchInput = Value.Get<float>();
}

void ADSimDronePawn::HandleRoll(const FInputActionValue& Value)
{
	RollInput = Value.Get<float>();
}

void ADSimDronePawn::ResetPitch(const FInputActionValue&)
{
	PitchInput = 0.f;
}

void ADSimDronePawn::ResetRoll(const FInputActionValue&)
{
	RollInput = 0.f;
}

void ADSimDronePawn::ResetYaw(const FInputActionValue&)
{
	YawInput = 0.f;
}

void ADSimDronePawn::ResetThrottle(const FInputActionValue&)
{
	ThrottleInput = 0.f;
}

void ADSimDronePawn::HandleMovementFromInput(float DeltaTime)
{
	const FVector UpMovement = FVector::UpVector * ThrottleInput * MoveSpeed * DeltaTime;
	AddActorWorldOffset(UpMovement, true);

	if (!FMath::IsNearlyZero(PitchInput))
	{
		const FVector ForwardMovement = GetActorForwardVector() * PitchInput * MoveSpeed * DeltaTime;
		AddActorWorldOffset(ForwardMovement, true);
	}

	if (!FMath::IsNearlyZero(RollInput))
	{
		const FVector RightMovement = GetActorRightVector() * RollInput * MoveSpeed * 0.5f * DeltaTime;
		AddActorWorldOffset(RightMovement, true);
	}

	const float YawDelta = YawInput * RotationSpeed * DeltaTime;
	FRotator RotationDelta = FRotator::ZeroRotator;
	RotationDelta.Yaw = YawDelta;

	AddActorLocalRotation(RotationDelta);

	const FRotator TargetTilt = FRotator(-PitchInput * MaxPitchAngle, 0.f, RollInput * MaxRollAngle);
	MeshComponent->SetRelativeRotation(
		FMath::RInterpTo(MeshComponent->GetRelativeRotation(), TargetTilt, DeltaTime, 5.f)
	);
}

void ADSimDronePawn::MoveAutopilotTowardsSafeTarget(float DeltaTime)
{
	if (!IsAutopilotEnabled())
	{
		return;
	}

	FVector TargetToUse = SafeFlightTarget;

	if (TargetToUse.IsNearlyZero())
	{
		TargetToUse = DesiredFlightTarget;
	}

	if (TargetToUse.IsNearlyZero())
	{
		return;
	}

	const FVector CurrentLocation = GetActorLocation();
	const FVector Direction = (TargetToUse - CurrentLocation).GetSafeNormal();

	if (Direction.IsNearlyZero())
	{
		return;
	}

	const FVector DesiredVelocity = Direction * AutopilotSpeed;

	CurrentAutopilotVelocity = FMath::VInterpTo(
		CurrentAutopilotVelocity,
		DesiredVelocity,
		DeltaTime,
		AutopilotAccelerationInterpSpeed
	);

	const FVector RequestedDelta = CurrentAutopilotVelocity * DeltaTime;
	const FVector BeforeMove = GetActorLocation();
	FHitResult MovementHit;
	AddActorWorldOffset(RequestedDelta, true, &MovementHit);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDroneCollisionTrace")))
		UE_LOG(LogTemp, Display, TEXT("[DroneMoveTrace] arena=%d frame=%llu world=%.6f mode=%d from=%s requested=%s applied=%s hit=%d penetration=%d actor=%s component=%s normal=%s"),
			ArenaId, static_cast<unsigned long long>(GFrameCounter), GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0,
			static_cast<int32>(AutopilotState), *BeforeMove.ToString(), *RequestedDelta.ToString(),
			*(GetActorLocation() - BeforeMove).ToString(), MovementHit.bBlockingHit ? 1 : 0,
			MovementHit.bStartPenetrating ? 1 : 0, *GetNameSafe(MovementHit.GetActor()),
			*GetNameSafe(MovementHit.GetComponent()), *MovementHit.ImpactNormal.ToString());

	const FRotator TargetRotation = CurrentAutopilotVelocity.Rotation();

	const FRotator NewRotation = FMath::RInterpTo(
		GetActorRotation(),
		TargetRotation,
		DeltaTime,
		AutopilotRotationInterpSpeed
	);

	SetActorRotation(NewRotation);
}

bool ADSimDronePawn::TryPrepareAttackDive()
{
	const bool bPhysicalAudit = FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision"));
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2")) && !bPhysicalAudit)
	{
		UE_LOG(LogTemp, Error, TEXT("[AttackV2Config] physical drone collision is required"));
		return false;
	}
	const bool bV2 = bPhysicalAudit && FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2"));
	if (bAttackDiveActive)
	{
		return true;
	}

	if (!HasValidTargetBot() || !GetWorld())
	{
		if (bPhysicalAudit) UE_LOG(LogTemp, Display, TEXT("[AttackPrepareFail] reason=invalid_target"));
		return false;
	}

	const float CurrentTime = GetWorld()->GetTimeSeconds();

	if (CurrentTime - LastAttackTime < AttackCooldown)
	{
		if (bPhysicalAudit) UE_LOG(LogTemp, Display, TEXT("[AttackPrepareFail] reason=cooldown elapsed=%.3f"), CurrentTime - LastAttackTime);
		return false;
	}

	const float DistanceToBot = FVector::Dist(GetActorLocation(), TargetBotActor->GetActorLocation());

	if (DistanceToBot > AttackDiveStartRange)
	{
		if (bPhysicalAudit) UE_LOG(LogTemp, Display, TEXT("[AttackPrepareFail] reason=range distance=%.3f"), DistanceToBot);
		return false;
	}

	bool bHasLineOfSight = true;

	if (IsValid(DronePerceptionComponent))
	{
		bHasLineOfSight = DronePerceptionComponent->HasLineOfSightToTarget();
	}

	if (!bHasLineOfSight)
	{
		if (bPhysicalAudit) UE_LOG(LogTemp, Display, TEXT("[AttackPrepareFail] reason=perception_los"));
		return false;
	}

	if (!IsValid(DroneFlightNavigationComponent))
	{
		if (bPhysicalAudit) UE_LOG(LogTemp, Display, TEXT("[AttackPrepareFail] reason=no_navigation"));
		return false;
	}

	FVector NewAttackTarget = FVector::ZeroVector;
	FHitResult GroundHit;

	const bool bFoundAttackTarget = DroneFlightNavigationComponent->FindAttackDiveTarget(
		TargetBotActor,
		NewAttackTarget,
		GroundHit
	);

	if (!bFoundAttackTarget)
	{
		if (bPhysicalAudit) UE_LOG(LogTemp, Display, TEXT("[AttackPrepareFail] reason=no_impact_target"));
		return false;
	}
	bool bV2Feasible = false;
	float V2InterceptTime = 0.f;
	if (bV2)
	{
		FParse::Value(FCommandLine::Get(), TEXT("DSimAttackV2Horizon="), AttackV2PredictionHorizonSeconds);
		FParse::Value(FCommandLine::Get(), TEXT("DSimAttackV2Correction="), AttackV2CorrectionIntervalSeconds);
		FParse::Value(FCommandLine::Get(), TEXT("DSimAttackV2TurnRate="), AttackV2MaxTurnDegreesPerSecond);
		FParse::Value(FCommandLine::Get(), TEXT("DSimAttackV2Duration="), AttackV2MaxDurationSeconds);
		FParse::Value(FCommandLine::Get(), TEXT("DSimAttackV2AimOffsetZ="), AttackV2AimOffsetZ);
		if (!FMath::IsFinite(AttackV2PredictionHorizonSeconds) || !FMath::IsFinite(AttackV2CorrectionIntervalSeconds) ||
			!FMath::IsFinite(AttackV2MaxTurnDegreesPerSecond) || !FMath::IsFinite(AttackV2MaxDurationSeconds) ||
			!FMath::IsFinite(AttackV2AimOffsetZ))
		{
			UE_LOG(LogTemp, Error, TEXT("[AttackV2Config] nonfinite parameter"));
			return false;
		}
		AttackV2PredictionHorizonSeconds = FMath::Clamp(AttackV2PredictionHorizonSeconds, 0.05f, 3.f);
		AttackV2CorrectionIntervalSeconds = FMath::Clamp(AttackV2CorrectionIntervalSeconds, 1.f / 120.f, 1.f);
		AttackV2MaxTurnDegreesPerSecond = FMath::Clamp(AttackV2MaxTurnDegreesPerSecond, 1.f, 720.f);
		AttackV2MaxDurationSeconds = FMath::Clamp(AttackV2MaxDurationSeconds, 0.2f, 8.f);
		AttackV2AimOffsetZ = FMath::Clamp(AttackV2AimOffsetZ, -100.f, 100.f);
		int32 FixedFPS = 0;
		FParse::Value(FCommandLine::Get(), TEXT("DSimFixedSimulationFPS="), FixedFPS);
		AttackV2CorrectionSchedule.Initialize(GFrameCounter, FixedFPS, AttackV2CorrectionIntervalSeconds);
		FVector Predicted;
		bV2Feasible = FDSimAttackDivePrediction::Solve(GetActorLocation(), TargetBotActor->GetActorLocation(),
			TargetBotActor->GetVelocity(), AttackDiveSpeed, AttackV2PredictionHorizonSeconds, Predicted, V2InterceptTime);
		// A WorldStatic trace may select a tree canopy. V2 uses a versioned offset
		// from the actual bot centre, independent of nearby scenery.
		NewAttackTarget = Predicted + FVector(0, 0, AttackV2AimOffsetZ);
		AttackV2PredictedBotLocation = Predicted;
	}

	FHitResult BlockingHit;

	const bool bPathClear = DroneFlightNavigationComponent->IsAttackDivePathClear(
		NewAttackTarget,
		TargetBotActor,
		BlockingHit
	);

	if (!bPathClear)
	{
		if (bPhysicalAudit) UE_LOG(LogTemp, Display, TEXT("[AttackPrepareFail] reason=path_blocked actor=%s component=%s impact=%s"),
			*GetNameSafe(BlockingHit.GetActor()), *GetNameSafe(BlockingHit.GetComponent()), *NewAttackTarget.ToString());
		// Наприклад, дерево між дроном і ботом — не починаємо піке.
		return false;
	}
	if (bV2)
		UE_LOG(LogTemp, Display, TEXT("[AttackV2Prediction] phase=start feasible=%d time=%.4f bot=%s predicted=%s impact=%s horizon=%.3f interval=%.3f turn_rate=%.3f duration=%.3f aim_offset_z=%.3f"),
			bV2Feasible ? 1 : 0, V2InterceptTime, *TargetBotActor->GetActorLocation().ToString(),
			*AttackV2PredictedBotLocation.ToString(), *NewAttackTarget.ToString(), AttackV2PredictionHorizonSeconds,
			AttackV2CorrectionIntervalSeconds, AttackV2MaxTurnDegreesPerSecond, AttackV2MaxDurationSeconds, AttackV2AimOffsetZ);

	AttackDiveTarget = NewAttackTarget;
	bAttackDiveActive = true;
	bAttackDiveV2Current = bV2;
	AttackV2LastCorrectionSeconds = CurrentTime;
	AttackDiveInitialBotLocation = TargetBotActor->GetActorLocation();
	AttackDiveClosestBotDistance = FVector::Dist(GetActorLocation(), AttackDiveInitialBotLocation);
	AttackDiveStartWorldSeconds = CurrentTime;
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))
		UE_LOG(LogTemp, Display, TEXT("[AttackAttempt] drone=%s target=%s impact=%s"),
			*GetNameSafe(this), *GetNameSafe(TargetBotActor), *AttackDiveTarget.ToString());
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveAudit")))
		UE_LOG(LogTemp, Display, TEXT("[AttackDiveAudit] event=start world=%.6f drone=%s drone_pos=%s drone_vel=%s bot_pos=%s bot_vel=%s impact=%s ground=%s radius=%.3f speed=%.3f"),
			CurrentTime, *GetNameSafe(this), *GetActorLocation().ToString(), *CurrentAutopilotVelocity.ToString(),
			*AttackDiveInitialBotLocation.ToString(), *TargetBotActor->GetVelocity().ToString(),
			*AttackDiveTarget.ToString(), *GroundHit.ImpactPoint.ToString(), AttackImpactRadius, AttackDiveSpeed);
	LastAttackTime = CurrentTime;

	SetDesiredFlightTarget(AttackDiveTarget);
	SetSafeFlightTarget(AttackDiveTarget);
	SetAutopilotState(EDroneAutopilotState::AttackRun);

	return true;
}

bool ADSimDronePawn::UpdateAttackDiveV2Target(float CurrentTime, bool bInitial)
{
	if (!bAttackDiveV2Current || !HasValidTargetBot() || !IsValid(DroneFlightNavigationComponent)) return false;
	if (!HasPhysicalLineOfSightToBot())
	{
		UE_LOG(LogTemp, Display, TEXT("[AttackBlocked] drone=%s reason=v2_visibility_lost"), *GetNameSafe(this));
		return false;
	}
	FVector Predicted;
	float InterceptTime = 0.f;
	const bool bFeasible = FDSimAttackDivePrediction::Solve(GetActorLocation(), TargetBotActor->GetActorLocation(),
		TargetBotActor->GetVelocity(), AttackDiveSpeed, AttackV2PredictionHorizonSeconds, Predicted, InterceptTime);
	FVector NewTarget;
	FHitResult BlockingHit;
	NewTarget = Predicted + FVector(0, 0, AttackV2AimOffsetZ);
	if (!DroneFlightNavigationComponent->IsAttackDivePathClear(NewTarget, TargetBotActor, BlockingHit))
	{
		UE_LOG(LogTemp, Display, TEXT("[AttackBlocked] drone=%s reason=v2_path actor=%s"),
			*GetNameSafe(this), *GetNameSafe(BlockingHit.GetActor()));
		return false;
	}
	AttackDiveTarget = NewTarget;
	AttackV2PredictedBotLocation = Predicted;
	AttackV2LastCorrectionSeconds = CurrentTime;
	SetDesiredFlightTarget(AttackDiveTarget);
	SetSafeFlightTarget(AttackDiveTarget);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveAudit")))
		UE_LOG(LogTemp, Display, TEXT("[AttackV2Prediction] phase=%s world=%.6f frame=%llu relative_step=%llu correction_index=%llu feasible=%d time=%.4f bot=%s predicted=%s impact=%s"),
			bInitial ? TEXT("start") : TEXT("correct"), CurrentTime,
			static_cast<unsigned long long>(GFrameCounter),
			static_cast<unsigned long long>(AttackV2CorrectionSchedule.IsEnabled() ? GFrameCounter - AttackV2CorrectionSchedule.StartFrame : 0),
			static_cast<unsigned long long>(AttackV2CorrectionSchedule.CorrectionIndex), bFeasible ? 1 : 0, InterceptTime,
			*TargetBotActor->GetActorLocation().ToString(), *Predicted.ToString(), *AttackDiveTarget.ToString());
	return true;
}

EDroneAttackDiveResult ADSimDronePawn::TickAttackDive(float DeltaTime)
{
	if (!bAttackDiveActive)
	{
		return EDroneAttackDiveResult::NotStarted;
	}

	if (!HasValidTargetBot())
	{
		if (bAttackDiveV2Current) UE_LOG(LogTemp, Display, TEXT("[AttackAborted] drone=%s reason=invalid_target"), *GetNameSafe(this));
		bAttackDiveActive = false;
		return EDroneAttackDiveResult::Failed;
	}
	if (bAttackDiveV2Current)
	{
		const float CurrentTime = GetWorld()->GetTimeSeconds();
		if (CurrentTime - AttackDiveStartWorldSeconds >= AttackV2MaxDurationSeconds)
		{
			bAttackDiveActive = false;
			UE_LOG(LogTemp, Display, TEXT("[AttackMiss] drone=%s reason=v2_duration closest=%.3f distance_bot=%.3f predicted=%s"),
				*GetNameSafe(this), AttackDiveClosestBotDistance,
				FVector::Dist(GetActorLocation(), TargetBotActor->GetActorLocation()), *AttackV2PredictedBotLocation.ToString());
			return EDroneAttackDiveResult::Failed;
		}
		const bool bCorrectionDue = AttackV2CorrectionSchedule.IsEnabled()
			? AttackV2CorrectionSchedule.IsDue(GFrameCounter)
			: CurrentTime - AttackV2LastCorrectionSeconds >= AttackV2CorrectionIntervalSeconds;
		if (bCorrectionDue)
		{
			AttackV2CorrectionSchedule.Consume(GFrameCounter);
			if (!UpdateAttackDiveV2Target(CurrentTime, false))
			{
				bAttackDiveActive = false;
				return EDroneAttackDiveResult::Blocked;
			}
		}
	}

	const FVector CurrentLocation = GetActorLocation();
	const float DistanceToImpact = FVector::Dist(CurrentLocation, AttackDiveTarget);
	const float DistanceToBot = FVector::Dist(CurrentLocation, TargetBotActor->GetActorLocation());
	const float EffectiveImpactRadius = bAttackDiveV2Current && IsValid(ExplodeSphereComponent)
		? FMath::Min(AttackImpactRadius, ExplodeSphereComponent->GetScaledSphereRadius() * 0.9f)
		: AttackImpactRadius;
	AttackDiveClosestBotDistance = FMath::Min(AttackDiveClosestBotDistance, DistanceToBot);

	if ((!bAttackDiveV2Current && DistanceToImpact <= AttackImpactRadius) || DistanceToBot <= EffectiveImpactRadius)
	{
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))
		{
			bAttackDiveActive = false;
			if (DistanceToBot > EffectiveImpactRadius)
			{
				if (FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveAudit")))
					UE_LOG(LogTemp, Display, TEXT("[AttackDiveAudit] event=miss world=%.6f drone_pos=%s bot_pos=%s bot_vel=%s bot_displacement=%.3f closest=%.3f distance_bot=%.3f distance_impact=%.3f elapsed=%.3f radius=%.3f los=%d"),
						GetWorld()->GetTimeSeconds(), *CurrentLocation.ToString(), *TargetBotActor->GetActorLocation().ToString(),
						*TargetBotActor->GetVelocity().ToString(), FVector::Dist(AttackDiveInitialBotLocation, TargetBotActor->GetActorLocation()),
						AttackDiveClosestBotDistance, DistanceToBot, DistanceToImpact,
						GetWorld()->GetTimeSeconds() - AttackDiveStartWorldSeconds, AttackImpactRadius, HasPhysicalLineOfSightToBot() ? 1 : 0);
				UE_LOG(LogTemp, Display, TEXT("[AttackMiss] drone=%s distance_to_bot=%.2f cached_impact=%s"),
					*GetNameSafe(this), DistanceToBot, *AttackDiveTarget.ToString());
				return EDroneAttackDiveResult::Failed;
			}
			if (!HasPhysicalLineOfSightToBot())
			{
				UE_LOG(LogTemp, Display, TEXT("[AttackBlocked] drone=%s distance_to_bot=%.2f reason=visibility"),
					*GetNameSafe(this), DistanceToBot);
				return EDroneAttackDiveResult::Blocked;
			}
			const bool bV2DamagePath = bAttackDiveV2Current;
			DroneExplode(bV2DamagePath ? EDroneExplosionSource::AttackDiveV2 : EDroneExplosionSource::AttackDiveV1);
			if (bPhysicalExplosionProcessed && !bV2DamagePath)
				UE_LOG(LogTemp, Display, TEXT("[AttackHit] drone=%s distance_to_bot=%.2f"), *GetNameSafe(this), DistanceToBot);
			return bPhysicalExplosionProcessed ? EDroneAttackDiveResult::Impact : EDroneAttackDiveResult::Failed;
		}
		ADSimCharacter* DSimCharacter = Cast<ADSimCharacter>(TargetBotActor);
		if (IsValid(DSimCharacter))
		{
			DSimCharacter->GetOverlappedDamage(100.0f);
		}

		bAttackDiveActive = false;
		DroneExplode(EDroneExplosionSource::AttackDiveV1);

		return EDroneAttackDiveResult::Impact;
	}

	const FVector Direction = (AttackDiveTarget - CurrentLocation).GetSafeNormal();

	if (Direction.IsNearlyZero())
	{
		if (bAttackDiveV2Current)
		{
			// The predicted point may be reached before the moving bot. Hold position
			// until the next bounded correction or the attack-duration deadline.
			CurrentAutopilotVelocity = FVector::ZeroVector;
			return EDroneAttackDiveResult::InProgress;
		}
		bAttackDiveActive = false;
		return EDroneAttackDiveResult::Failed;
	}

	FVector SteeringDirection = Direction;
	if (bAttackDiveV2Current && !CurrentAutopilotVelocity.IsNearlyZero())
	{
		const FVector CurrentDirection = CurrentAutopilotVelocity.GetSafeNormal();
		const float AngleDegrees = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(FVector::DotProduct(CurrentDirection, Direction), -1.f, 1.f)));
		const float MaxTurn = AttackV2MaxTurnDegreesPerSecond * FMath::Max(0.f, DeltaTime);
		if (AngleDegrees > MaxTurn && AngleDegrees > KINDA_SMALL_NUMBER)
			SteeringDirection = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(CurrentDirection, Direction), MaxTurn / AngleDegrees).RotateVector(CurrentDirection).GetSafeNormal();
	}
	const FVector DesiredVelocity = SteeringDirection * AttackDiveSpeed;

	CurrentAutopilotVelocity = FMath::VInterpTo(
		CurrentAutopilotVelocity,
		DesiredVelocity,
		DeltaTime,
		AttackDiveAccelerationInterpSpeed
	);

	const FVector MoveDelta = CurrentAutopilotVelocity * DeltaTime;
	const FVector NewLocation = CurrentLocation + MoveDelta;

	UE_LOG(LogTemp, Warning,
	       TEXT("Dive: Current=%s Target=%s Dir=%s Vel=%s Delta=%s DistImpact=%.2f DT=%.4f"),
	       *CurrentLocation.ToString(),
	       *AttackDiveTarget.ToString(),
	       *Direction.ToString(),
	       *CurrentAutopilotVelocity.ToString(),
	       *MoveDelta.ToString(),
	       DistanceToImpact,
	       DeltaTime
	);

	FHitResult SweepHit;
	const bool bV2AtMove = bAttackDiveV2Current;
	const float V2AttackStartAtMove = AttackDiveStartWorldSeconds;

	SetActorLocation(
		NewLocation,
		true,
		&SweepHit,
		ETeleportType::None
	);
	// Swept movement invokes OnComponentHit synchronously. A real Environment
	// collision can finish/reset the episode inside SetActorLocation; do not
	// process that same hit against a new or cleared episode state.
	if (bV2AtMove && (!bAttackDiveActive || !bAttackDiveV2Current ||
		AttackDiveStartWorldSeconds != V2AttackStartAtMove))
	{
		UE_LOG(LogTemp, Display, TEXT("[AttackV2ReentrantTerminal] drone=%s blocking=%d actor=%s"),
			*GetNameSafe(this), SweepHit.bBlockingHit ? 1 : 0, *GetNameSafe(SweepHit.GetActor()));
		return EDroneAttackDiveResult::Blocked;
	}
	AttackDiveClosestBotDistance = FMath::Min(AttackDiveClosestBotDistance,
		FVector::Dist(GetActorLocation(), TargetBotActor->GetActorLocation()));

	if (SweepHit.bBlockingHit)
	{
		UE_LOG(LogTemp, Warning,
		       TEXT("Dive blocked by: %s at %s"),
		       *GetNameSafe(SweepHit.GetActor()),
		       *SweepHit.ImpactPoint.ToString()
		);

		AActor* HitActor = SweepHit.GetActor();

		if (IsValid(HitActor) && HitActor == TargetBotActor)
		{
			if (FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))
			{
				bAttackDiveActive = false;
				if (!HasPhysicalLineOfSightToBot())
				{
					UE_LOG(LogTemp, Display, TEXT("[AttackBlocked] drone=%s reason=visibility_after_sweep"), *GetNameSafe(this));
					return EDroneAttackDiveResult::Blocked;
				}
				DroneExplode(bAttackDiveV2Current ? EDroneExplosionSource::AttackDiveV2 : EDroneExplosionSource::AttackDiveV1);
				return bPhysicalExplosionProcessed ? EDroneAttackDiveResult::Impact : EDroneAttackDiveResult::Failed;
			}
			ADSimCharacter* DSimCharacter = Cast<ADSimCharacter>(TargetBotActor);
			if (IsValid(DSimCharacter))
			{
				DSimCharacter->GetOverlappedDamage(100.0f);
			}

			bAttackDiveActive = false;
			DroneExplode(EDroneExplosionSource::AttackDiveV1);

			return EDroneAttackDiveResult::Impact;
		}

		const float HitToImpactDistance = FVector::Dist(SweepHit.ImpactPoint, AttackDiveTarget);
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))
		{
			bAttackDiveActive = false;
			bPhysicalBlockingContact = IsValid(HitActor) && HitActor->ActorHasTag("Environment");
			DroneExplode(bAttackDiveV2Current ? EDroneExplosionSource::AttackDiveV2 : EDroneExplosionSource::AttackDiveV1);
			bPhysicalBlockingContact = false;
			UE_LOG(LogTemp, Display, TEXT("[AttackBlocked] drone=%s actor=%s hit_to_impact=%.2f"),
				*GetNameSafe(this), *GetNameSafe(HitActor), HitToImpactDistance);
			return EDroneAttackDiveResult::Blocked;
		}

		if (HitToImpactDistance <= AttackImpactRadius * 1.5f)
		{
			bAttackDiveActive = false;
			DroneExplode(EDroneExplosionSource::AttackDiveV1);

			return EDroneAttackDiveResult::Impact;
		}

		bAttackDiveActive = false;
		DroneExplode(EDroneExplosionSource::AttackDiveV1);

		return EDroneAttackDiveResult::Blocked;
	}

	const FRotator TargetRotation = CurrentAutopilotVelocity.Rotation();

	const FRotator NewRotation = FMath::RInterpTo(
		GetActorRotation(),
		TargetRotation,
		DeltaTime,
		AttackDiveRotationInterpSpeed
	);

	SetActorRotation(NewRotation);

	return EDroneAttackDiveResult::InProgress;
}

void ADSimDronePawn::AbortAttackDive()
{
	if (bAttackDiveV2Current && bAttackDiveActive && !bPhysicalExplosionProcessed)
		UE_LOG(LogTemp, Display, TEXT("[AttackAborted] drone=%s reason=lifecycle_stop"), *GetNameSafe(this));
	bAttackDiveActive = false;
	bAttackDiveV2Current = false;
	AttackV2CorrectionSchedule.Reset();
	AttackDiveTarget = FVector::ZeroVector;
	CurrentAutopilotVelocity = FVector::ZeroVector;

	if (AutopilotState == EDroneAutopilotState::AttackRun)
	{
		SetAutopilotState(EDroneAutopilotState::Pursuit);
	}
}

void ADSimDronePawn::ResetAutopilotRuntime()
{
	bPhysicalExplosionProcessed = false;
	bPhysicalBlockingContact = false;
	GetWorldTimerManager().ClearTimer(AutopilotStartDelayTimer);
	if (IsValid(DroneFlightNavigationComponent)) DroneFlightNavigationComponent->ResetNavigationRuntime();

	bWaitingForAutopilotStart = false;

	AbortAttackDive();

	DesiredFlightTarget = FVector::ZeroVector;
	SafeFlightTarget = FVector::ZeroVector;
	CurrentAutopilotVelocity = FVector::ZeroVector;
	LastAttackTime = -1000.0f;

	SetAutopilotState(EDroneAutopilotState::Idle);
}

void ADSimDronePawn::StartAutopilotLogic()
{
	GetWorldTimerManager().ClearTimer(AutopilotStartDelayTimer);

	bWaitingForAutopilotStart = false;

	if (DroneControlMode == EDroneControlMode::HumanControlled)
	{
		return;
	}

	if (!IsValid(StateTreeComponent))
	{
		return;
	}
	if (!IsValid(TargetBotActor))
	{
		UE_LOG(LogTemp, Warning, TEXT("[DroneStateTreeStartup] Start deferred for %s: target bot is not assigned"),
			*GetNameSafe(this));
		return;
	}

	if (AutopilotStartDelay <= 0.0f)
	{
		StateTreeComponent->StartLogic();
		return;
	}

	bWaitingForAutopilotStart = true;
	SetAutopilotState(EDroneAutopilotState::Idle);

	GetWorldTimerManager().SetTimer(
		AutopilotStartDelayTimer,
		this,
		&ADSimDronePawn::FinishAutopilotStartDelay,
		FParse::Param(FCommandLine::Get(), TEXT("DSimQuantizeFixedTimers"))
			? FMath::Max(0.0f, AutopilotStartDelay - 0.0001f) : AutopilotStartDelay,
		false
	);
}

void ADSimDronePawn::FinishAutopilotStartDelay()
{
	bWaitingForAutopilotStart = false;

	if (DroneControlMode == EDroneControlMode::HumanControlled)
	{
		return;
	}

	if (!IsValid(StateTreeComponent))
	{
		return;
	}

	StateTreeComponent->StartLogic();
}

FVector ADSimDronePawn::SampleRandomAttackOffset()
{
	const auto Sample = [this](float Minimum, float Maximum)
	{
		return bUseScenarioStream ? ScenarioStream.FRandRange(Minimum, Maximum) : FMath::RandRange(Minimum, Maximum);
	};
	return FVector(Sample(-RandomAttackOffset, RandomAttackOffset),
		Sample(-RandomAttackOffset, RandomAttackOffset), Sample(0.0f, RandomAttackOffset));
}

void ADSimDronePawn::StopAutopilotLogic()
{
	GetWorldTimerManager().ClearTimer(AutopilotStartDelayTimer);

	bWaitingForAutopilotStart = false;

	SetAutopilotState(EDroneAutopilotState::Stopped);
	AbortAttackDive();

	CurrentAutopilotVelocity = FVector::ZeroVector;

	if (IsValid(StateTreeComponent))
	{
		StateTreeComponent->StopLogic(TEXT("Simulation episode stopped"));
	}
}
