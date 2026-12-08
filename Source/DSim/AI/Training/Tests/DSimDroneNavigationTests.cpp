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
	UWorld* World = nullptr;
	for (const FWorldContext& Context : GEngine->GetWorldContexts())
	{
		if (Context.WorldType == EWorldType::Editor && Context.World()) { World = Context.World(); break; }
	}
	if (!TestNotNull(TEXT("Editor world"), World)) return false;

	FActorSpawnParameters Spawn;
	Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	ADSimDronePawn* Drone = World->SpawnActor<ADSimDronePawn>(FVector(0, 0, 500), FRotator::ZeroRotator, Spawn);
	AActor* Wall = World->SpawnActor<AActor>(FVector(500, 0, 500), FRotator::ZeroRotator, Spawn);
	if (!TestNotNull(TEXT("Drone"), Drone) || !TestNotNull(TEXT("Wall"), Wall)) return false;
	UBoxComponent* Box = NewObject<UBoxComponent>(Wall);
	Wall->SetRootComponent(Box);
	Box->SetBoxExtent(FVector(50, 3000, 3000));
	Box->SetCollisionObjectType(ECC_WorldStatic);
	Box->SetCollisionResponseToAllChannels(ECR_Block);
	Box->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Box->RegisterComponent();
	UDSimDroneFlightNavigationComponent* Nav = Drone->FindComponentByClass<UDSimDroneFlightNavigationComponent>();
	if (!TestNotNull(TEXT("Navigation"), Nav)) { Wall->Destroy(); Drone->Destroy(); return false; }

	const FVector Target(1000, 0, 500);
	FVector Safe;
	TestFalse(TEXT("Barrier prevents every direct and candidate route"), Nav->FindSafeFlightTarget(Target, Safe));
	TestTrue(TEXT("No route holds current position"), Safe.Equals(Drone->GetActorLocation(), 1.0));
	Wall->SetActorLocation(FVector(0, 0, 500));
	TestFalse(TEXT("Initial penetration is blocked"), Nav->FindSafeFlightTarget(Target, Safe));
	Wall->SetActorLocation(FVector(5000, 0, 500));
	TestTrue(TEXT("Route recovers after obstacle removal"), Nav->FindSafeFlightTarget(Target, Safe));
	TestTrue(TEXT("Recovered target is destination"), Safe.Equals(Target, 1.0));
	Nav->ResetNavigationRuntime();
	TestTrue(TEXT("Navigation target resets"), Nav->GetLastSafeTarget().IsNearlyZero());
	Wall->Destroy();
	Drone->Destroy();
	return true;
}
#endif
