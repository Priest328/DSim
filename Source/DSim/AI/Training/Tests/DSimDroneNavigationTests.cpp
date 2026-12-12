#include "DSim/Character/Drone/DSimDronePawn.h"
#include "DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Components/BoxComponent.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Misc/AutomationTest.h"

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
#endif
