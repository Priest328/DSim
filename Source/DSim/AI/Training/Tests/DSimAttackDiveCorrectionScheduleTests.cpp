#include "Misc/AutomationTest.h"
#include "DSim/Character/Drone/DSimAttackDiveCorrectionSchedule.h"

#if WITH_DEV_AUTOMATION_TESTS
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimAttackDiveCorrectionScheduleTest,
	"DSim.Drone.AttackDiveCorrectionSchedule",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDSimAttackDiveCorrectionScheduleTest::RunTest(const FString& Parameters)
{
	(void)Parameters;
	FDSimAttackDiveCorrectionSchedule Schedule;
	Schedule.Initialize(100, 60, 0.1f);
	TestEqual(TEXT("Six fixed ticks per correction"), Schedule.IntervalFrames, 6u);
	TestFalse(TEXT("Not due at step five"), Schedule.IsDue(105));
	TestTrue(TEXT("Due at step six"), Schedule.IsDue(106));
	Schedule.Consume(106);
	TestEqual(TEXT("First correction index"), Schedule.CorrectionIndex, 1ull);
	TestEqual(TEXT("Second deadline"), Schedule.NextFrame, 112ull);
	Schedule.Consume(113);
	TestEqual(TEXT("Late tick keeps original phase"), Schedule.NextFrame, 118ull);
	Schedule.Consume(130);
	TestEqual(TEXT("Skipped deadlines do not drift"), Schedule.NextFrame, 136ull);
	TestEqual(TEXT("Correction index reflects fixed ticks"), Schedule.CorrectionIndex, 5ull);
	Schedule.Reset();
	TestFalse(TEXT("Reset disables old attack deadline"), Schedule.IsDue(10000));
	Schedule.Initialize(700, 0, 0.1f);
	TestFalse(TEXT("Variable DeltaTime uses wall-independent simulation-time fallback"), Schedule.IsEnabled());
	Schedule.Initialize(1000, 120, 0.1f);
	TestEqual(TEXT("120 Hz uses twelve ticks"), Schedule.IntervalFrames, 12u);
	Schedule.Initialize(500, 60, 0.1f);
	Schedule.Consume(500 + 60 * 3600);
	TestEqual(TEXT("One simulated hour has no accumulated deadline drift"), Schedule.NextFrame,
		static_cast<uint64>(500 + 60 * 3600 + 6));
	return true;
}
#endif
