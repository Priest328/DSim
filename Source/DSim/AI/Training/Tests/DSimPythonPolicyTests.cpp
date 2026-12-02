#include "DSim/AI/Training/DSimPythonPolicyBackend.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimPythonPolicyStaleReplyTest, "DSim.Bridge.StaleReply",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDSimPythonPolicyStaleReplyTest::RunTest(const FString&)
{
	UDSimPythonPolicyBackend* Backend = NewObject<UDSimPythonPolicyBackend>(GetTransientPackage());
	Backend->bEpisodeActive = true;
	Backend->bEpisodeStarted = true;
	Backend->bRequestPending = true;
	Backend->PendingId.Agent.RunId = 12;
	Backend->PendingId.Agent.PairIndex = 0;
	Backend->PendingId.EpisodeId = 2;
	Backend->PendingId.StepIndex = 0;
	Backend->PendingSpec.DiscreteActions = { EBotAction::TowardGoal, EBotAction::TowardCover, EBotAction::RandomMove };
	Backend->RequestedObservation.Values = { 0.25f, -0.5f };
	const FString Stale = TEXT("{\"type\":\"action_response\",\"protocol_version\":1,\"schema_version\":1,\"run_id\":12,\"pair_index\":0,\"episode_id\":1,\"step_index\":0,\"action\":{\"kind\":\"discrete\",\"value\":1}}");
	Backend->HandleText(Stale);
	TestTrue(TEXT("Stale reply leaves request pending"), Backend->bRequestPending);
	TestFalse(TEXT("Stale reply cannot become ready"), Backend->bReady);
	const FString Valid = Stale.Replace(TEXT("\"episode_id\":1"), TEXT("\"episode_id\":2"));
	Backend->HandleText(Valid);
	TestTrue(TEXT("Current reply ready"), Backend->bReady);
	TestFalse(TEXT("Current request completed"), Backend->bRequestPending);
	Backend->HandleText(Valid);
	TestTrue(TEXT("Duplicate reply ignored"), Backend->bReady);
	FDSimAction Action;
	TestTrue(TEXT("Action delivered once"), Backend->SelectAction(FDSimObservation(), Backend->PendingSpec, Action));
	TestEqual(TEXT("Expected action"), Action.DiscreteAction, EBotAction::TowardGoal);
	FDSimObservation LaterObservation;
	LaterObservation.Values = { 9.0f, 9.0f };
	TestEqual(TEXT("Action retains requested observation"),
		Backend->GetSelectedObservation(LaterObservation).Values[0], 0.25f);
	return true;
}
#endif
