#include "Misc/AutomationTest.h"
#include "DSim/Character/Drone/DSimAttackDivePrediction.h"

#if WITH_DEV_AUTOMATION_TESTS
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimAttackDivePredictionTest, "DSim.Drone.AttackDivePrediction",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDSimAttackDivePredictionTest::RunTest(const FString& Parameters)
{
	(void)Parameters;
	FVector Predicted;
	float Time = 0.f;
	TestTrue(TEXT("Stationary target is feasible"), FDSimAttackDivePrediction::Solve(
		FVector(0, 0, 200), FVector(900, 0, 70), FVector::ZeroVector, 900.f, 2.f, Predicted, Time));
	TestTrue(TEXT("Stationary intercept time"), FMath::IsNearlyEqual(Time, 1.f, 1e-4f));
	TestTrue(TEXT("Stationary point unchanged"), Predicted.Equals(FVector(900, 0, 70), 1e-3f));
	TestTrue(TEXT("Moving target has bounded intercept"), FDSimAttackDivePrediction::Solve(
		FVector::ZeroVector, FVector(900, 0, 70), FVector(200, 0, 0), 900.f, 2.f, Predicted, Time));
	TestTrue(TEXT("Moving target time"), FMath::IsNearlyEqual(Time, 900.f / 700.f, 1e-3f));
	TestTrue(TEXT("Moving target point"), FMath::IsNearlyEqual(Predicted.X, 900.f + 200.f * Time, 1e-3f));
	TestFalse(TEXT("Faster escaping target infeasible"), FDSimAttackDivePrediction::Solve(
		FVector::ZeroVector, FVector(900, 0, 70), FVector(1000, 0, 0), 900.f, 2.f, Predicted, Time));
	TestTrue(TEXT("Infeasible fallback remains current bot location"), Predicted.Equals(FVector(900, 0, 70), 1e-3f));
	TestFalse(TEXT("Horizon excludes later intercept"), FDSimAttackDivePrediction::Solve(
		FVector::ZeroVector, FVector(900, 0, 70), FVector::ZeroVector, 900.f, 0.5f, Predicted, Time));
	return true;
}
#endif
