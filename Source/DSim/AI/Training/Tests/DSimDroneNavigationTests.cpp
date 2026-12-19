#include "DSim/Character/Drone/DSimDronePawn.h"
#include "DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/Actors/DSimCoverActor.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Components/BoxComponent.h"
#include "Components/StaticMeshComponent.h"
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
	for (ADSimCoverActor* Cover : Covers)
	{
		if (!Cover || !Cover->MeshComp) continue;
		const FBoxSphereBounds Bounds = Cover->MeshComp->Bounds;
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
#endif
