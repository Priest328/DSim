#include "DSim/Character/Drone/DSimDronePawn.h"
#include "DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/Actors/DSimCoverActor.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Components/BoxComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Misc/AutomationTest.h"
#include "EngineUtils.h"
#include "NavigationSystem.h"
#include "NavigationPath.h"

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
#endif
