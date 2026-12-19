#include "DSim/Character/Drone/DSimDronePawn.h"
#include "DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.h"
#include "DSim/Character/Drone/Components/DSimDronePerceptionComponent.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/Actors/DSimCoverActor.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Components/BoxComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "PhysicsEngine/BodySetup.h"
#include "PhysicsEngine/PhysicsSettings.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Misc/AutomationTest.h"
#include "EngineUtils.h"
#include "NavigationSystem.h"
#include "NavigationPath.h"
#include "UObject/UObjectGlobals.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimDroneNavigationGeometryTest, "DSim.Drone.NavigationGeometry",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDSimDroneNavigationGeometryTest::RunTest(const FString&)
{
	UWorld* World = UWorld::CreateWorld(EWorldType::Game, false);
	if (!TestNotNull(TEXT("Isolated world"), World)) return false;

	FActorSpawnParameters Spawn;
	Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	const FVector Origin(0, 0, 500);
	const FVector Target = Origin + FVector(1000, 0, 0);
	ADSimDronePawn* Drone = World->SpawnActor<ADSimDronePawn>(Origin, FRotator::ZeroRotator, Spawn);
	if (!TestNotNull(TEXT("Drone"), Drone)) { World->DestroyWorld(false); return false; }
	auto* Nav = Drone->FindComponentByClass<UDSimDroneFlightNavigationComponent>();
	if (!TestNotNull(TEXT("Navigation"), Nav)) { World->DestroyWorld(false); return false; }
	// Verify the baseline route in a world containing no map geometry before introducing a wall.
	FVector Safe;
	if (!TestTrue(TEXT("Baseline direct route is clear"), Nav->FindSafeFlightTarget(Target, Safe) && Safe.Equals(Target, 1.0)))
	{ World->DestroyWorld(false); return false; }
	AActor* Wall = World->SpawnActor<AActor>(Origin + FVector(500, 0, 0), FRotator::ZeroRotator, Spawn);
	if (!TestNotNull(TEXT("Wall"), Wall)) { World->DestroyWorld(false); return false; }
	UBoxComponent* Box = NewObject<UBoxComponent>(Wall);
	Wall->SetRootComponent(Box);
	Box->SetBoxExtent(FVector(50, 3000, 3000));
	Box->SetCollisionObjectType(ECC_WorldStatic);
	Box->SetCollisionResponseToAllChannels(ECR_Block);
	Box->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Box->RegisterComponent();
	TestFalse(TEXT("Barrier prevents every direct and candidate route"), Nav->FindSafeFlightTarget(Target, Safe));
	TestTrue(TEXT("No route holds current position"), Safe.Equals(Drone->GetActorLocation(), 1.0));
	Wall->SetActorLocation(Origin);
	TestFalse(TEXT("Initial penetration is blocked"), Nav->FindSafeFlightTarget(Target, Safe));
	Wall->SetActorLocation(Origin + FVector(5000, 0, 0));
	TestTrue(TEXT("Route recovers after obstacle removal"), Nav->FindSafeFlightTarget(Target, Safe));
	TestTrue(TEXT("Recovered target is destination"), Safe.Equals(Target, 1.0));
	Nav->ResetNavigationRuntime();
	TestTrue(TEXT("Navigation target resets"), Nav->GetLastSafeTarget().IsNearlyZero());
	Wall->Destroy();
	Drone->Destroy();
	World->DestroyWorld(false);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimDroneRootSweepTest, "DSim.Drone.RootSweepSemantics",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDSimDroneRootSweepTest::RunTest(const FString&)
{
	UWorld* World = UWorld::CreateWorld(EWorldType::Game, false);
	if (!TestNotNull(TEXT("Isolated collision world"), World)) return false;
	FActorSpawnParameters Spawn;
	Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	UClass* BlueprintClass = LoadClass<ADSimDronePawn>(nullptr, TEXT("/Game/Blueprints/Drone/BP_DronePawn.BP_DronePawn_C"));
	if (!TestNotNull(TEXT("Actual drone Blueprint class"), BlueprintClass)) { World->DestroyWorld(false); return false; }
	const FVector Start(0, 0, 500), Requested(1000, 0, 0);
	ADSimDronePawn* Drone = World->SpawnActor<ADSimDronePawn>(BlueprintClass, Start, FRotator::ZeroRotator, Spawn);
	AActor* Wall = World->SpawnActor<AActor>(Start + FVector(500, 0, 0), FRotator::ZeroRotator, Spawn);
	if (!TestNotNull(TEXT("Blueprint drone"), Drone) || !TestNotNull(TEXT("Wall"), Wall))
	{ World->DestroyWorld(false); return false; }
	UBoxComponent* Root = Cast<UBoxComponent>(Drone->GetRootComponent());
	UBoxComponent* WallBox = NewObject<UBoxComponent>(Wall);
	if (!TestNotNull(TEXT("Swept drone box root"), Root) || !TestNotNull(TEXT("Wall collision"), WallBox))
	{ World->DestroyWorld(false); return false; }
	Wall->SetRootComponent(WallBox);
	WallBox->SetBoxExtent(FVector(50, 500, 500));
	WallBox->SetCollisionObjectType(ECC_WorldStatic);
	WallBox->SetCollisionResponseToAllChannels(ECR_Block);
	WallBox->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	WallBox->RegisterComponent();
	Wall->SetActorLocation(Start + FVector(500, 0, 0), false, nullptr, ETeleportType::TeleportPhysics);
	Root->SetGenerateOverlapEvents(false); // Keep the diagnostic move from invoking explosion callbacks.
	const ECollisionResponse OriginalResponse = Root->GetCollisionResponseToChannel(ECC_WorldStatic);
	const FVector OriginalExtent = Root->GetScaledBoxExtent();
	const UStaticMeshComponent* VisualMesh = Drone->FindComponentByClass<UStaticMeshComponent>();
	UE_LOG(LogTemp, Display, TEXT("[DroneRootBounds] root_extent=%s visual_mesh=%s mesh_extent=%s"),
		*OriginalExtent.ToString(), *GetNameSafe(VisualMesh), VisualMesh ? *VisualMesh->Bounds.BoxExtent.ToString() : TEXT("None"));
	if (VisualMesh && VisualMesh->GetStaticMesh())
	{
		const UBodySetup* Body = VisualMesh->GetStaticMesh()->GetBodySetup();
		UE_LOG(LogTemp, Display, TEXT("[DroneVisualAsset] mesh=%s relative=%s local_bounds=%s box_collision=%d sphere_collision=%d convex_collision=%d"),
			*VisualMesh->GetStaticMesh()->GetPathName(), *VisualMesh->GetRelativeTransform().ToHumanReadableString(),
			*VisualMesh->GetStaticMesh()->GetBounds().BoxExtent.ToString(), Body ? Body->AggGeom.BoxElems.Num() : -1,
			Body ? Body->AggGeom.SphereElems.Num() : -1, Body ? Body->AggGeom.ConvexElems.Num() : -1);
	}
	FHitResult LegacyHit;
	Drone->AddActorWorldOffset(Requested, true, &LegacyHit);
	const FVector LegacyApplied = Drone->GetActorLocation() - Start;
	UE_LOG(LogTemp, Display, TEXT("[DroneRootSweep] profile=%s response=%d extent=%s requested=%s applied=%s blocking=%d actor=%s component=%s normal=%s"),
		*Root->GetCollisionProfileName().ToString(), static_cast<int32>(OriginalResponse), *OriginalExtent.ToString(),
		*Requested.ToString(), *LegacyApplied.ToString(), LegacyHit.bBlockingHit ? 1 : 0,
		*GetNameSafe(LegacyHit.GetActor()), *GetNameSafe(LegacyHit.GetComponent()), *LegacyHit.ImpactNormal.ToString());
	if (OriginalResponse != ECR_Block)
	{
		TestFalse(TEXT("Overlap response does not produce a blocking sweep hit"), LegacyHit.bBlockingHit);
		TestTrue(TEXT("Legacy root crosses solid wall"), LegacyApplied.X > 900.0);
	}
	Root->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Root->SetCollisionResponseToChannel(ECC_WorldStatic, ECR_Block);
	Root->SetBoxExtent(FVector(120, 120, 60), true);
	Drone->SetActorLocation(Start, false, nullptr, ETeleportType::TeleportPhysics);
	FHitResult BlockedHit;
	Drone->AddActorWorldOffset(Requested, true, &BlockedHit);
	const FVector BlockedApplied = Drone->GetActorLocation() - Start;
	UE_LOG(LogTemp, Display, TEXT("[DroneRootSweep] corrected requested=%s applied=%s blocking=%d penetration=%d actor=%s component=%s normal=%s"),
		*Requested.ToString(), *BlockedApplied.ToString(), BlockedHit.bBlockingHit ? 1 : 0,
		BlockedHit.bStartPenetrating ? 1 : 0, *GetNameSafe(BlockedHit.GetActor()),
		*GetNameSafe(BlockedHit.GetComponent()), *BlockedHit.ImpactNormal.ToString());
	TestTrue(TEXT("Blocking root stops at wall without initial penetration"),
		BlockedHit.bBlockingHit && !BlockedHit.bStartPenetrating && BlockedHit.GetActor() == Wall &&
		BlockedApplied.X > 0.0 && BlockedApplied.X < 500.0);
	WallBox->SetBoxExtent(FVector(0.5, 500, 500), true);
	Drone->SetActorLocation(Start, false, nullptr, ETeleportType::TeleportPhysics);
	FHitResult ThinHit;
	Drone->AddActorWorldOffset(FVector(10000, 0, 0), true, &ThinHit);
	UE_LOG(LogTemp, Display, TEXT("[DroneThinSweep] requested=10000 applied=%.3f hit=%d actor=%s penetration=%d"),
		Drone->GetActorLocation().X - Start.X, ThinHit.bBlockingHit ? 1 : 0,
		*GetNameSafe(ThinHit.GetActor()), ThinHit.bStartPenetrating ? 1 : 0);
	TestTrue(TEXT("One-centimeter blocking wall prevents high-speed sweep tunneling"),
		ThinHit.bBlockingHit && !ThinHit.bStartPenetrating && ThinHit.GetActor() == Wall &&
		Drone->GetActorLocation().X < 500.0);
	WallBox->SetBoxExtent(FVector(50, 500, 500), true);
	Root->SetBoxExtent(FVector(120, 40, 40), true);
	Drone->SetActorRotation(FRotator::ZeroRotator);
	Drone->SetActorLocation(Start, false, nullptr, ETeleportType::TeleportPhysics);
	FHitResult AlignedHit;
	Drone->AddActorWorldOffset(Requested, true, &AlignedHit);
	const float AlignedTravel = Drone->GetActorLocation().X - Start.X;
	Drone->SetActorRotation(FRotator(0, 90, 0));
	Drone->SetActorLocation(Start, false, nullptr, ETeleportType::TeleportPhysics);
	FHitResult TurnedHit;
	Drone->AddActorWorldOffset(Requested, true, &TurnedHit);
	const float TurnedTravel = Drone->GetActorLocation().X - Start.X;
	UE_LOG(LogTemp, Display, TEXT("[DroneRotatedSweep] aligned=%.3f turned=%.3f aligned_hit=%d turned_hit=%d"),
		AlignedTravel, TurnedTravel, AlignedHit.bBlockingHit ? 1 : 0, TurnedHit.bBlockingHit ? 1 : 0);
	TestTrue(TEXT("Swept box respects actor orientation"),
		AlignedHit.bBlockingHit && TurnedHit.bBlockingHit && TurnedTravel > AlignedTravel + 50.0f);
	Drone->SetActorRotation(FRotator::ZeroRotator);
	WallBox->SetCollisionResponseToChannel(ECC_Pawn, ECR_Overlap);
	Drone->SetActorLocation(Start, false, nullptr, ETeleportType::TeleportPhysics);
	FHitResult NonblockingHit;
	Drone->AddActorWorldOffset(Requested, true, &NonblockingHit);
	TestTrue(TEXT("Intentional overlap wall can be traversed"), !NonblockingHit.bBlockingHit && Drone->GetActorLocation().X > 900.0);
	Wall->Destroy(); Drone->Destroy(); World->DestroyWorld(false);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimRuntimeCoverGeometryTest, "DSim.Map.RuntimeCoverGeometry",
	EAutomationTestFlags::ClientContext | EAutomationTestFlags::EngineFilter)

bool FDSimRuntimeCoverGeometryTest::RunTest(const FString&)
{
	UWorld* World = nullptr;
	for (const FWorldContext& Context : GEngine->GetWorldContexts())
	{
		if (Context.WorldType == EWorldType::Game && Context.World()) { World = Context.World(); break; }
	}
	if (!TestNotNull(TEXT("Game world"), World)) return false;
	TArray<ADSimCoverActor*> Covers;
	for (TActorIterator<ADSimCoverActor> It(World); It; ++It) Covers.Add(*It);
	TestTrue(TEXT("Runtime cover actors exist"), !Covers.IsEmpty());
	int32 BlockingCovers = 0;
	bool bLoggedHornbeamShape = false;
	for (ADSimCoverActor* Cover : Covers)
	{
		if (!Cover || !Cover->MeshComp) continue;
		const FBoxSphereBounds Bounds = Cover->MeshComp->Bounds;
		if (!bLoggedHornbeamShape && Cover->MeshComp->GetStaticMesh())
		{
			const UBodySetup* Body = Cover->MeshComp->GetStaticMesh()->GetBodySetup();
			UE_LOG(LogTemp, Display, TEXT("[RuntimeHornbeamShape] actor=%s mesh=%s bounds_center=%s bounds_extent=%s collision_trace=%d resolved_trace=%d project_default=%d collision_enabled=%d visibility_response=%d static_response=%d physics_state=%d box=%d capsule=%d sphere=%d convex=%d"),
				*GetNameSafe(Cover), *Cover->MeshComp->GetStaticMesh()->GetPathName(), *Bounds.Origin.ToString(),
				*Bounds.BoxExtent.ToString(), Body ? static_cast<int32>(Body->CollisionTraceFlag) : -1,
				Body ? static_cast<int32>(Body->CollisionTraceFlag == CTF_UseDefault
					? UPhysicsSettings::Get()->DefaultShapeComplexity : Body->CollisionTraceFlag) : -1,
				static_cast<int32>(UPhysicsSettings::Get()->DefaultShapeComplexity),
				static_cast<int32>(Cover->MeshComp->GetCollisionEnabled()),
				static_cast<int32>(Cover->MeshComp->GetCollisionResponseToChannel(ECC_Visibility)),
				static_cast<int32>(Cover->MeshComp->GetCollisionResponseToChannel(ECC_WorldStatic)),
				Cover->MeshComp->IsPhysicsStateCreated() ? 1 : 0,
				Body ? Body->AggGeom.BoxElems.Num() : -1, Body ? Body->AggGeom.SphylElems.Num() : -1,
				Body ? Body->AggGeom.SphereElems.Num() : -1, Body ? Body->AggGeom.ConvexElems.Num() : -1);
			if (Body)
			{
				for (const FKBoxElem& Elem : Body->AggGeom.BoxElems)
				{
					const FVector BoxWorldCenter = Cover->MeshComp->GetComponentTransform().TransformPosition(Elem.Center);
					UE_LOG(LogTemp, Display, TEXT("[RuntimeHornbeamBox] local_center=%s world_center=%s rotation=%s size=(%.3f,%.3f,%.3f) component_scale=%s"),
						*Elem.Center.ToString(), *BoxWorldCenter.ToString(),
						*Elem.Rotation.ToString(), Elem.X, Elem.Y, Elem.Z,
						*Cover->MeshComp->GetComponentScale().ToString());
					FCollisionQueryParams SimpleParams;
					SimpleParams.bTraceComplex = false;
					FCollisionQueryParams ComplexParams;
					ComplexParams.bTraceComplex = true;
					const FVector BoxStart = BoxWorldCenter - FVector(Elem.X + 100, 0, 0);
					const FVector BoxEnd = BoxWorldCenter + FVector(Elem.X + 100, 0, 0);
					FHitResult SimpleHit, ComplexHit;
					const bool bSimple = Cover->MeshComp->LineTraceComponent(SimpleHit, BoxStart, BoxEnd, SimpleParams);
					const bool bComplex = Cover->MeshComp->LineTraceComponent(ComplexHit, BoxStart, BoxEnd, ComplexParams);
					UE_LOG(LogTemp, Display, TEXT("[RuntimeHornbeamBoxTrace] start=%s end=%s simple=%d simple_hit=%s complex=%d complex_hit=%s"),
						*BoxStart.ToString(), *BoxEnd.ToString(), bSimple ? 1 : 0, *SimpleHit.ImpactPoint.ToString(),
						bComplex ? 1 : 0, *ComplexHit.ImpactPoint.ToString());
				}
				for (const FKSphereElem& Elem : Body->AggGeom.SphereElems)
					UE_LOG(LogTemp, Display, TEXT("[RuntimeHornbeamSphere] center=%s radius=%.3f"),
						*Elem.Center.ToString(), Elem.Radius);
			}
			for (const float HeightFraction : {0.15f, 0.8f})
			{
				const float Z = Bounds.Origin.Z - Bounds.BoxExtent.Z + 2.0f * Bounds.BoxExtent.Z * HeightFraction;
				const FVector LowStart(Bounds.Origin.X - Bounds.BoxExtent.X - 200, Bounds.Origin.Y, Z);
				const FVector LowEnd(Bounds.Origin.X + Bounds.BoxExtent.X + 200, Bounds.Origin.Y, Z);
				FHitResult SectionHit;
				World->LineTraceSingleByChannel(SectionHit, LowStart, LowEnd, ECC_Visibility);
				FHitResult StaticHit;
				World->LineTraceSingleByChannel(StaticHit, LowStart, LowEnd, ECC_WorldStatic);
				FCollisionQueryParams WorldSimpleParams;
				WorldSimpleParams.bTraceComplex = false;
				FCollisionQueryParams WorldComplexParams;
				WorldComplexParams.bTraceComplex = true;
				FHitResult WorldSimpleHit, WorldComplexHit;
				const bool bWorldSimple = World->LineTraceSingleByChannel(WorldSimpleHit, LowStart, LowEnd,
					ECC_Visibility, WorldSimpleParams);
				const bool bWorldComplex = World->LineTraceSingleByChannel(WorldComplexHit, LowStart, LowEnd,
					ECC_Visibility, WorldComplexParams);
				FCollisionQueryParams DirectSimpleParams;
				DirectSimpleParams.bTraceComplex = false;
				FCollisionQueryParams DirectComplexParams;
				DirectComplexParams.bTraceComplex = true;
				FHitResult DirectSimpleHit, DirectComplexHit;
				const bool bDirectSimple = Cover->MeshComp->LineTraceComponent(DirectSimpleHit, LowStart, LowEnd, DirectSimpleParams);
				const bool bDirectComplex = Cover->MeshComp->LineTraceComponent(DirectComplexHit, LowStart, LowEnd, DirectComplexParams);
				UE_LOG(LogTemp, Display, TEXT("[RuntimeHornbeamSection] height_fraction=%.2f start=%s end=%s hit=%s component=%s blocking=%d"),
					HeightFraction, *LowStart.ToString(), *LowEnd.ToString(), *GetNameSafe(SectionHit.GetActor()),
					*GetNameSafe(SectionHit.GetComponent()), SectionHit.bBlockingHit ? 1 : 0);
				UE_LOG(LogTemp, Display, TEXT("[RuntimeHornbeamWorldStatic] height_fraction=%.2f hit=%s component=%s blocking=%d"),
					HeightFraction, *GetNameSafe(StaticHit.GetActor()), *GetNameSafe(StaticHit.GetComponent()),
					StaticHit.bBlockingHit ? 1 : 0);
				UE_LOG(LogTemp, Display, TEXT("[RuntimeHornbeamDirect] height_fraction=%.2f simple=%d simple_impact=%s complex=%d complex_impact=%s"),
					HeightFraction, bDirectSimple ? 1 : 0, *DirectSimpleHit.ImpactPoint.ToString(),
					bDirectComplex ? 1 : 0, *DirectComplexHit.ImpactPoint.ToString());
				UE_LOG(LogTemp, Display, TEXT("[RuntimeHornbeamWorldModes] height_fraction=%.2f simple=%d simple_actor=%s simple_component=%s complex=%d complex_actor=%s"),
					HeightFraction, bWorldSimple ? 1 : 0, *GetNameSafe(WorldSimpleHit.GetActor()),
					*GetNameSafe(WorldSimpleHit.GetComponent()), bWorldComplex ? 1 : 0,
					*GetNameSafe(WorldComplexHit.GetActor()));
			}
			bLoggedHornbeamShape = true;
		}
		const FVector Start = Bounds.Origin - FVector(Bounds.BoxExtent.X + 200, 0, 0);
		const FVector End = Bounds.Origin + FVector(Bounds.BoxExtent.X + 200, 0, 0);
		FHitResult Hit;
		const bool bHit = World->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility);
		if (bHit && Hit.GetActor() == Cover && Hit.bBlockingHit)
		{
			++BlockingCovers;
			UE_LOG(LogTemp, Display, TEXT("[RuntimeCoverTrace] cover=%s start=%s end=%s hit_actor=%s hit_component=%s blocking=%d"),
				*GetNameSafe(Cover), *Start.ToString(), *End.ToString(), *GetNameSafe(Hit.GetActor()),
				*GetNameSafe(Hit.GetComponent()), Hit.bBlockingHit ? 1 : 0);
		}
	}
	TestTrue(TEXT("At least one cover physically blocks ECC_Visibility"), BlockingCovers > 0);
	Covers.Sort([](const ADSimCoverActor& A, const ADSimCoverActor& B)
	{
		return A.GetActorLocation().Y < B.GetActorLocation().Y;
	});
	for (int32 Sample = 0; Sample < 4 && !Covers.IsEmpty(); ++Sample)
	{
		ADSimCoverActor* Cover = Covers[(Sample * (Covers.Num() - 1)) / 3];
		if (!Cover || !Cover->MeshComp || !Cover->MeshComp->GetStaticMesh()) continue;
		const UBodySetup* Body = Cover->MeshComp->GetStaticMesh()->GetBodySetup();
		if (!Body || Body->AggGeom.BoxElems.IsEmpty()) continue;
		const FKBoxElem& Box = Body->AggGeom.BoxElems[0];
		const FTransform Transform = Cover->MeshComp->GetComponentTransform();
		const FVector Center = Transform.TransformPosition(Box.Center);
		for (const float HeightFraction : {-0.3f, 0.0f, 0.3f})
		{
			const FVector AtHeight = Center + Transform.TransformVectorNoScale(FVector(0, 0, Box.Z * HeightFraction));
			for (int32 Axis = 0; Axis < 2; ++Axis)
			{
				const FVector LocalDirection = Axis == 0 ? FVector::ForwardVector : FVector::RightVector;
				const FVector Direction = Transform.TransformVectorNoScale(LocalDirection).GetSafeNormal();
				const float HalfLength = (Axis == 0 ? Box.X : Box.Y) * 0.5f;
				const FVector Start = AtHeight - Direction * (HalfLength + 150.0f);
				const FVector End = AtHeight + Direction * (HalfLength + 150.0f);
				FCollisionQueryParams Params; Params.bTraceComplex = false;
				FHitResult DirectHit, WorldHit;
				const bool bDirect = Cover->MeshComp->LineTraceComponent(DirectHit, Start, End, Params);
				const bool bWorld = World->LineTraceSingleByChannel(WorldHit, Start, End, ECC_Visibility, Params);
				UE_LOG(LogTemp, Display, TEXT("[HornbeamSample] sample=%d actor=%s axis=%d height=%.2f start=%s end=%s direct_simple=%d world_simple=%d world_actor=%s"),
					Sample, *GetNameSafe(Cover), Axis, HeightFraction, *Start.ToString(), *End.ToString(),
					bDirect ? 1 : 0, bWorld ? 1 : 0, *GetNameSafe(WorldHit.GetActor()));
				TestTrue(FString::Printf(TEXT("Hornbeam sample %d trunk simple collision axis %d height %.2f"),
					Sample, Axis, HeightFraction), bDirect);
			}
		}
		const FVector Outside = Center + Transform.TransformVectorNoScale(FVector(0, Box.Y * 0.5f + 150.f, -Box.Z * 0.3f));
		FCollisionQueryParams Params; Params.bTraceComplex = false;
		FHitResult OutsideHit;
		const bool bOutside = Cover->MeshComp->LineTraceComponent(OutsideHit,
			Outside - FVector(100, 0, 0), Outside + FVector(100, 0, 0), Params);
		UE_LOG(LogTemp, Display, TEXT("[HornbeamOutside] sample=%d actor=%s start=%s direct_simple=%d"),
			Sample, *GetNameSafe(Cover), *Outside.ToString(), bOutside ? 1 : 0);
		TestFalse(FString::Printf(TEXT("Hornbeam sample %d no oversized low collision"), Sample), bOutside);
	}
	UNavigationSystemV1* Navigation = UNavigationSystemV1::GetCurrent(World);
	if (!TestNotNull(TEXT("Runtime navigation system"), Navigation)) return false;
	for (TActorIterator<ADSimCharacter> Bot(World); Bot; ++Bot)
	{
		int32 Reachable = 0;
		FNavLocation BotNav;
		const bool bBotOnNav = Navigation->ProjectPointToNavigation(Bot->GetActorLocation(), BotNav, FVector(300, 300, 500));
		for (ADSimCoverActor* Cover : Covers)
		{
			if (!bBotOnNav) break;
			if (FVector::Dist2D(Bot->GetActorLocation(), Cover->GetActorLocation()) > 5000) continue;
			FNavLocation CoverNav;
			if (!Navigation->ProjectPointToNavigation(Cover->GetActorLocation(), CoverNav, FVector(300, 300, 500))) continue;
			UNavigationPath* Path = UNavigationSystemV1::FindPathToLocationSynchronously(World,
				BotNav.Location, CoverNav.Location);
			if (Path && Path->IsValid() && !Path->IsPartial()) { ++Reachable; break; }
		}
		UE_LOG(LogTemp, Display, TEXT("[RuntimeCoverPath] bot=%s start=%s projected=%d reachable_cover=%d"),
			*GetNameSafe(*Bot), *Bot->GetActorLocation().ToString(), bBotOnNav ? 1 : 0, Reachable);
		TestTrue(FString::Printf(TEXT("Bot %s has reachable cover"), *GetNameSafe(*Bot)), Reachable > 0);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimDroneRuntimeCrashPathTest, "DSim.Drone.RuntimeCrashPath",
	EAutomationTestFlags::ClientContext | EAutomationTestFlags::EngineFilter)

bool FDSimDroneRuntimeCrashPathTest::RunTest(const FString&)
{
	if (!FParse::Param(FCommandLine::Get(), TEXT("DSimPhysicalCrashProbe")))
	{
		UE_LOG(LogTemp, Display, TEXT("[DroneCrashProbe] SKIP: opt-in flag absent"));
		return true;
	}
	if (!TestTrue(TEXT("Physical collision mode enabled"), FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))) return false;
	UWorld* World = nullptr;
	for (const FWorldContext& Context : GEngine->GetWorldContexts())
		if (Context.WorldType == EWorldType::Game && Context.World()) { World = Context.World(); break; }
	if (!TestNotNull(TEXT("Active game world"), World)) return false;
	ADSimDronePawn* Drone = nullptr;
	for (TActorIterator<ADSimDronePawn> It(World); It; ++It)
		if (It->ArenaId == 0) { Drone = *It; break; }
	if (!TestNotNull(TEXT("Arena zero drone"), Drone)) return false;
	UBoxComponent* Root = Cast<UBoxComponent>(Drone->GetRootComponent());
	if (!TestNotNull(TEXT("Swept drone collision root"), Root)) return false;
	if (!TestTrue(TEXT("Root blocks WorldStatic"), Root->GetCollisionResponseToChannel(ECC_WorldStatic) == ECR_Block)) return false;
	Drone->StopAutopilotLogic();
	Root->SetGenerateOverlapEvents(false); // Test the blocking hit; the explosion sphere still queries overlap.
	const FVector Start = Drone->GetActorLocation() + FVector(0, 0, 3000);
	Drone->SetActorLocation(Start, false, nullptr, ETeleportType::TeleportPhysics);
	FActorSpawnParameters Spawn;
	Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AActor* Wall = World->SpawnActor<AActor>(Start + FVector(500, 0, 0), FRotator::ZeroRotator, Spawn);
	if (!TestNotNull(TEXT("Environment wall"), Wall)) return false;
	Wall->Tags.Add(TEXT("Environment"));
	UBoxComponent* Box = NewObject<UBoxComponent>(Wall);
	Wall->SetRootComponent(Box);
	Box->SetBoxExtent(FVector(50, 500, 500));
	Box->SetCollisionObjectType(ECC_WorldStatic);
	Box->SetCollisionResponseToAllChannels(ECR_Block);
	Box->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Box->RegisterComponent();
	Wall->SetActorLocation(Start + FVector(500, 0, 0), false, nullptr, ETeleportType::TeleportPhysics);
	FHitResult Hit;
	const FVector Requested(1000, 0, 0);
	Drone->AddActorWorldOffset(Requested, true, &Hit);
	UE_LOG(LogTemp, Display, TEXT("[DroneCrashProbe] frame=%llu world=%.6f start=%s requested=%s applied=%s blocking=%d penetration=%d actor=%s component=%s normal=%s"),
		static_cast<unsigned long long>(GFrameCounter), World->GetTimeSeconds(), *Start.ToString(),
		*Requested.ToString(), *(Drone->GetActorLocation() - Start).ToString(), Hit.bBlockingHit ? 1 : 0,
		Hit.bStartPenetrating ? 1 : 0, *GetNameSafe(Hit.GetActor()), *GetNameSafe(Hit.GetComponent()), *Hit.ImpactNormal.ToString());
	const bool bContact = Hit.bBlockingHit && !Hit.bStartPenetrating && Hit.GetActor() == Wall;
	TestTrue(TEXT("Actual swept collision with tagged environment wall"), bContact);
	Wall->Destroy();
	return bContact;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimDroneRuntimeMapCollisionTest, "DSim.Drone.RuntimeMapCollision",
	EAutomationTestFlags::ClientContext | EAutomationTestFlags::EngineFilter)

bool FDSimDroneRuntimeMapCollisionTest::RunTest(const FString&)
{
	FString Category;
	if (!FParse::Value(FCommandLine::Get(), TEXT("DSimMapCollisionProbe="), Category))
	{
		UE_LOG(LogTemp, Display, TEXT("[DroneMapCollision] SKIP: opt-in flag absent"));
		return true;
	}
	if (!TestTrue(TEXT("Physical mode enabled"), FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))) return false;
	UWorld* World = nullptr;
	for (const FWorldContext& Context : GEngine->GetWorldContexts())
		if (Context.WorldType == EWorldType::Game && Context.World()) { World = Context.World(); break; }
	if (!TestNotNull(TEXT("Game world"), World)) return false;
	ADSimDronePawn* Drone = nullptr;
	for (TActorIterator<ADSimDronePawn> It(World); It; ++It)
		if (It->ArenaId == 0) { Drone = *It; break; }
	if (!TestNotNull(TEXT("Arena zero drone"), Drone)) return false;
	AActor* Obstacle = nullptr;
	UPrimitiveComponent* Geometry = nullptr;
	const bool bTrunk = Category.Equals(TEXT("Trunk"), ESearchCase::IgnoreCase);
	const bool bFloor = Category.Equals(TEXT("Floor"), ESearchCase::IgnoreCase);
	if (Category.Equals(TEXT("Cover"), ESearchCase::IgnoreCase) || bTrunk)
	{
		for (TActorIterator<ADSimCoverActor> It(World); It; ++It)
		{
			if (It->MeshComp && It->MeshComp->GetCollisionResponseToChannel(ECC_Pawn) == ECR_Block)
			{ Obstacle = *It; Geometry = It->MeshComp; break; }
		}
	}
	else if (bFloor)
	{
		for (TActorIterator<AStaticMeshActor> It(World); It; ++It)
		{
			if (It->ActorHasTag(TEXT("Environment")) && It->GetStaticMeshComponent())
			{ Obstacle = *It; Geometry = It->GetStaticMeshComponent(); break; }
		}
	}
	else { AddError(TEXT("Unsupported map-collision category")); return false; }
	if (!TestNotNull(TEXT("Map obstacle"), Obstacle) || !TestNotNull(TEXT("Map geometry"), Geometry)) return false;
	const FVector Center = bTrunk
		? Geometry->Bounds.Origin - FVector(0, 0, Geometry->Bounds.BoxExtent.Z * 0.7f)
		: Geometry->Bounds.Origin;
	const FVector Extent = Geometry->Bounds.BoxExtent;
	const FVector Start = bFloor
		? Center + FVector(0, 0, Extent.Z + 500) : Center - FVector(Extent.X + 200, 0, 0);
	const FVector End = bFloor
		? Center - FVector(0, 0, Extent.Z + 500) : Center + FVector(Extent.X + 200, 0, 0);
	FCollisionQueryParams Params;
	Params.bTraceComplex = false; // The drone's navigation, perception and attack queries use simple collision.
	Params.AddIgnoredActor(Drone);
	FHitResult Trace;
	World->LineTraceSingleByChannel(Trace, Start, End, ECC_Visibility, Params);
	UE_LOG(LogTemp, Display, TEXT("[DroneMapTrace] category=%s start=%s end=%s hit=%s component=%s blocking=%d"),
		*Category, *Start.ToString(), *End.ToString(), *GetNameSafe(Trace.GetActor()),
		*GetNameSafe(Trace.GetComponent()), Trace.bBlockingHit ? 1 : 0);
	// Nearby Hornbeams overlap bounds. Use the actual first hit, but require the requested map category.
	const bool bExpectedTrace = Trace.bBlockingHit &&
		(bFloor
			? Trace.GetActor() && Trace.GetActor()->IsA<AStaticMeshActor>()
			: Trace.GetActor() && Trace.GetActor()->IsA<ADSimCoverActor>());
	if (!TestTrue(TEXT("Trace hits requested map category"), bExpectedTrace)) return false;
	Obstacle = Trace.GetActor();
	Drone->StopAutopilotLogic();
	Drone->SetActorLocation(Start, false, nullptr, ETeleportType::TeleportPhysics);
	FHitResult Sweep;
	Drone->AddActorWorldOffset(End - Start, true, &Sweep);
	UE_LOG(LogTemp, Display, TEXT("[DroneMapSweep] category=%s start=%s requested=%s applied=%s hit=%s component=%s blocking=%d penetration=%d normal=%s"),
		*Category, *Start.ToString(), *(End - Start).ToString(), *(Drone->GetActorLocation() - Start).ToString(),
		*GetNameSafe(Sweep.GetActor()), *GetNameSafe(Sweep.GetComponent()), Sweep.bBlockingHit ? 1 : 0,
		Sweep.bStartPenetrating ? 1 : 0, *Sweep.ImpactNormal.ToString());
	const bool bExpectedSweep = Sweep.bBlockingHit && !Sweep.bStartPenetrating &&
		(bFloor
			? Sweep.GetActor() && Sweep.GetActor()->IsA<AStaticMeshActor>()
			: Sweep.GetActor() && Sweep.GetActor()->IsA<ADSimCoverActor>());
	return TestTrue(TEXT("Swept drone blocked by requested map category"), bExpectedSweep);
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimDroneRuntimeAttackIntegrityTest, "DSim.Drone.RuntimeAttackIntegrity",
	EAutomationTestFlags::ClientContext | EAutomationTestFlags::EngineFilter)

bool FDSimDroneRuntimeAttackIntegrityTest::RunTest(const FString&)
{
	FString Mode;
	if (!FParse::Value(FCommandLine::Get(), TEXT("DSimAttackProbe="), Mode))
	{
		UE_LOG(LogTemp, Display, TEXT("[DroneAttackProbe] SKIP: opt-in flag absent"));
		return true;
	}
	if (!TestTrue(TEXT("Physical mode enabled"), FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")))) return false;
	UWorld* World = nullptr;
	for (const FWorldContext& Context : GEngine->GetWorldContexts())
		if (Context.WorldType == EWorldType::Game && Context.World()) { World = Context.World(); break; }
	if (!TestNotNull(TEXT("Game world"), World)) return false;
	ADSimDronePawn* Drone = nullptr;
	for (TActorIterator<ADSimDronePawn> It(World); It; ++It)
		if (It->ArenaId == 0) { Drone = *It; break; }
	if (!TestNotNull(TEXT("Arena zero drone"), Drone)) return false;
	ADSimCharacter* Bot = Cast<ADSimCharacter>(Drone->GetTargetBot());
	if (!TestNotNull(TEXT("Target bot"), Bot)) return false;
	const FVector OriginalBotLocation = Bot->GetActorLocation();
	const FVector OriginalDroneLocation = Drone->GetActorLocation();
	Drone->StopAutopilotLogic();
	// An empty diagnostic volume avoids the map's Hornbeam canopy intercepting the initial dive path.
	const FVector BotStart(-100000, 0, 10000);
	const FVector DroneStart = BotStart + FVector(-600, 0, 310);
	Bot->SetActorLocation(BotStart, false, nullptr, ETeleportType::TeleportPhysics);
	Drone->SetActorLocation(DroneStart, false, nullptr, ETeleportType::TeleportPhysics);
	if (UDSimDronePerceptionComponent* Perception = Drone->FindComponentByClass<UDSimDronePerceptionComponent>())
		Perception->UpdatePerception();
	FCollisionQueryParams Params; Params.AddIgnoredActor(Drone);
	FHitResult InitialLOS;
	World->LineTraceSingleByChannel(InitialLOS, DroneStart, BotStart, ECC_Visibility, Params);
	UE_LOG(LogTemp, Display, TEXT("[DroneAttackProbe] mode=%s stage=initial_los hit=%s component=%s blocking=%d"),
		*Mode, *GetNameSafe(InitialLOS.GetActor()), *GetNameSafe(InitialLOS.GetComponent()), InitialLOS.bBlockingHit ? 1 : 0);
	if (!TestTrue(TEXT("Initial attack path visible"), !InitialLOS.bBlockingHit || InitialLOS.GetActor() == Bot)) return false;
	if (!TestTrue(TEXT("Attack preparation succeeds"), Drone->TryPrepareAttackDive())) return false;
	const FVector Cached = Drone->GetAttackDiveTarget();
	AActor* Wall = nullptr;
	if (Mode.Equals(TEXT("Stale"), ESearchCase::IgnoreCase))
	{
		Drone->SetActorLocation(Cached, false, nullptr, ETeleportType::TeleportPhysics);
		Bot->SetActorLocation(BotStart + FVector(1000, 0, 0), false, nullptr, ETeleportType::TeleportPhysics);
	}
	else if (Mode.Equals(TEXT("Blocked"), ESearchCase::IgnoreCase))
	{
		Drone->SetActorLocation(BotStart - FVector(60, 0, 0), false, nullptr, ETeleportType::TeleportPhysics);
		FActorSpawnParameters Spawn;
		Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		Wall = World->SpawnActor<AActor>(BotStart - FVector(30, 0, 0), FRotator::ZeroRotator, Spawn);
		if (!TestNotNull(TEXT("Attack wall"), Wall)) return false;
		UBoxComponent* Box = NewObject<UBoxComponent>(Wall);
		Wall->SetRootComponent(Box);
		Box->SetBoxExtent(FVector(5, 150, 300));
		Box->SetCollisionObjectType(ECC_WorldStatic);
		Box->SetCollisionResponseToAllChannels(ECR_Block);
		Box->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
		Box->RegisterComponent();
		Wall->SetActorLocation(BotStart - FVector(30, 0, 0), false, nullptr, ETeleportType::TeleportPhysics);
	}
	else if (Mode.Equals(TEXT("CoverBlocked"), ESearchCase::IgnoreCase) ||
		Mode.Equals(TEXT("TrunkBlocked"), ESearchCase::IgnoreCase) ||
		Mode.Equals(TEXT("CoverExit"), ESearchCase::IgnoreCase))
	{
		bool bFound = false;
		const bool bExit = Mode.Equals(TEXT("CoverExit"), ESearchCase::IgnoreCase);
		const bool bTrunk = Mode.Equals(TEXT("TrunkBlocked"), ESearchCase::IgnoreCase);
		for (TActorIterator<ADSimCoverActor> It(World); It && !bFound; ++It)
		{
			if (!It->MeshComp) continue;
			const FVector Center = bTrunk
				? It->MeshComp->Bounds.Origin - FVector(0, 0, It->MeshComp->Bounds.BoxExtent.Z * 0.7f)
				: It->MeshComp->Bounds.Origin;
			const FVector Extent = It->MeshComp->Bounds.BoxExtent;
			const FVector A = Center - FVector(Extent.X + 200, 0, 0);
			const FVector B = Center + FVector(Extent.X + 200, 0, 0);
			FHitResult TreeHit;
			if (!World->LineTraceSingleByChannel(TreeHit, A, B, ECC_Visibility, Params) ||
				!TreeHit.GetActor() || !TreeHit.GetActor()->IsA<ADSimCoverActor>()) continue;
			const FVector D = TreeHit.ImpactPoint - FVector(30, 0, 0);
			const FVector T = TreeHit.ImpactPoint + FVector(30, 0, 0);
			FHitResult ShortHit;
			World->LineTraceSingleByChannel(ShortHit, D, T, ECC_Visibility, Params);
			if (!ShortHit.bBlockingHit || !ShortHit.GetActor()->IsA<ADSimCoverActor>()) continue;
			FVector BotTarget = T;
			if (bExit)
			{
				bool bClearExit = false;
				for (const float Lateral : {-20.f, 20.f, -30.f, 30.f, -40.f, 40.f, -55.f, 55.f, -70.f, 70.f})
				{
					const FVector Candidate = T + FVector(0, Lateral, 0);
					if (FVector::Dist(D, Candidate) > 75.0f) continue;
					FHitResult ExitHit;
					const bool bBlocked = World->LineTraceSingleByChannel(ExitHit, D, Candidate, ECC_Visibility, Params);
					if (!bBlocked || ExitHit.GetActor() == Bot)
					{ BotTarget = Candidate; bClearExit = true; break; }
				}
				if (!bClearExit) continue;
			}
			Drone->SetActorLocation(D, false, nullptr, ETeleportType::TeleportPhysics);
			if (bExit)
			{
				Bot->SetActorLocation(T, false, nullptr, ETeleportType::TeleportPhysics);
				FHitResult ProtectedHit;
				World->LineTraceSingleByChannel(ProtectedHit, D, Bot->GetActorLocation(), ECC_Visibility, Params);
				if (!TestTrue(TEXT("Bot starts physically protected by cover"),
					ProtectedHit.bBlockingHit && ProtectedHit.GetActor() && ProtectedHit.GetActor()->IsA<ADSimCoverActor>())) return false;
			}
			Bot->SetActorLocation(BotTarget, false, nullptr, ETeleportType::TeleportPhysics);
			bFound = true;
			UE_LOG(LogTemp, Display, TEXT("[DroneAttackCover] mode=%s cover=%s component=%s impact=%s drone=%s bot=%s protected_bot=%s"),
				*Mode,
				*GetNameSafe(ShortHit.GetActor()), *GetNameSafe(ShortHit.GetComponent()),
				*ShortHit.ImpactPoint.ToString(), *D.ToString(), *BotTarget.ToString(), *T.ToString());
		}
		if (!TestTrue(TEXT("A real BP_Cover visibility configuration was found"), bFound)) return false;
	}
	else if (Mode.Equals(TEXT("Exposed"), ESearchCase::IgnoreCase))
		Drone->SetActorLocation(Cached, false, nullptr, ETeleportType::TeleportPhysics);
	else { AddError(TEXT("Unsupported attack probe mode")); return false; }
	FHitResult CurrentLOS;
	World->LineTraceSingleByChannel(CurrentLOS, Drone->GetActorLocation(), Bot->GetActorLocation(), ECC_Visibility, Params);
	if (UDSimBotAgentComponent* Agent = Bot->FindComponentByClass<UDSimBotAgentComponent>())
	{
		const FDSimObservation Observation = Agent->Observe();
		UE_LOG(LogTemp, Display, TEXT("[DroneAttackObservation] mode=%s cover_between=%g visibility_blocked=%d observation_count=%d"),
			*Mode, Observation.Values.IsValidIndex(12) ? Observation.Values[12] : -1.0f,
			CurrentLOS.bBlockingHit && CurrentLOS.GetActor() != Bot ? 1 : 0, Observation.Values.Num());
		if (Mode.Equals(TEXT("CoverBlocked"), ESearchCase::IgnoreCase) ||
			Mode.Equals(TEXT("TrunkBlocked"), ESearchCase::IgnoreCase))
			TestTrue(TEXT("Physical cover_between marks blocked cover"), Observation.Values.IsValidIndex(12) && Observation.Values[12] > 0.5f);
		if (Mode.Equals(TEXT("CoverExit"), ESearchCase::IgnoreCase))
			TestTrue(TEXT("Physical cover_between clears after leaving cover"), Observation.Values.IsValidIndex(12) && Observation.Values[12] < 0.5f);
	}
	const EDroneAttackDiveResult Result = Drone->TickAttackDive(1.0f / 60.0f);
	UE_LOG(LogTemp, Display, TEXT("[DroneAttackProbe] mode=%s cached=%s drone=%s bot=%s los_actor=%s los_component=%s los_blocking=%d result=%d"),
		*Mode, *Cached.ToString(), *Drone->GetActorLocation().ToString(), *Bot->GetActorLocation().ToString(),
		*GetNameSafe(CurrentLOS.GetActor()), *GetNameSafe(CurrentLOS.GetComponent()), CurrentLOS.bBlockingHit ? 1 : 0,
		static_cast<int32>(Result));
	if (Wall) Wall->Destroy();
	if (Result != EDroneAttackDiveResult::Impact)
	{
		// Remove the diagnostic proximity before the next world tick can deliver a new overlap.
		Bot->SetActorLocation(OriginalBotLocation, false, nullptr, ETeleportType::TeleportPhysics);
		Drone->SetActorLocation(OriginalDroneLocation, false, nullptr, ETeleportType::TeleportPhysics);
		Drone->AbortAttackDive();
	}
	const EDroneAttackDiveResult Expected = (Mode.Equals(TEXT("Exposed"), ESearchCase::IgnoreCase) ||
		Mode.Equals(TEXT("CoverExit"), ESearchCase::IgnoreCase))
		? EDroneAttackDiveResult::Impact : Mode.Equals(TEXT("Blocked"), ESearchCase::IgnoreCase)
			|| Mode.Equals(TEXT("CoverBlocked"), ESearchCase::IgnoreCase)
			|| Mode.Equals(TEXT("TrunkBlocked"), ESearchCase::IgnoreCase)
			? EDroneAttackDiveResult::Blocked : EDroneAttackDiveResult::Failed;
	return TestTrue(TEXT("Attack result matches current physical situation"), Result == Expected);
}
#endif
