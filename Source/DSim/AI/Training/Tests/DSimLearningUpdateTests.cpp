#include "DSim/AI/ML/DSimReinforcementLearningComp.h"
#include "DSim/AI/ML/DSimTDQLearningAlgorithmComponent.h"
#include "DSim/AI/ML/DSimSarsaAlgorithmComponent.h"
#include "DSim/AI/ML/DSimDoubleQLearningAlgorithmComponent.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/AI/Training/DSimSynchronizedQCore.h"
#include "DSim/AI/Training/Tests/DSimTestPolicyBackend.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/Actors/DSimCoverActor.h"
#include "Engine/World.h"
#include "Misc/Paths.h"
#include "Misc/FileHelper.h"
#include "UObject/UnrealType.h"
#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

IMPLEMENT_COMPLEX_AUTOMATION_TEST(FDSimQUpdateTest, "DSim.Learning.QUpdate",
 EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
void FDSimQUpdateTest::GetTests(TArray<FString>& Names, TArray<FString>& Commands) const
{
 for (const TCHAR* Name : {TEXT("Episodic"), TEXT("TD"), TEXT("SARSA"), TEXT("DoubleQ"), TEXT("TacticalTDV1"), TEXT("TacticalSarsaV1"), TEXT("TacticalDoubleQV1"), TEXT("TacticalEpisodicV1"), TEXT("TacticalTDV2"), TEXT("TacticalSarsaV2"), TEXT("TacticalDoubleQV2"), TEXT("TacticalEpisodicV2"), TEXT("TacticalTDV3"), TEXT("TacticalSarsaV3"), TEXT("TacticalDoubleQV3"), TEXT("TacticalEpisodicV3"), TEXT("TacticalTDV4"), TEXT("TacticalSarsaV4"), TEXT("TacticalDoubleQV4"), TEXT("TacticalEpisodicV4"), TEXT("TacticalTDV5"), TEXT("TacticalSarsaV5"), TEXT("TacticalDoubleQV5"), TEXT("TacticalEpisodicV5")})
 { Names.Add(Name); Commands.Add(Name); }
}
bool FDSimQUpdateTest::RunTest(const FString& Kind)
{
 AActor* OwnerA=NewObject<AActor>(); AActor* OwnerB=NewObject<AActor>();
 const EBotAction Action=EBotAction::TowardGoal;
 const int32 TacticalVersion=Kind.StartsWith(TEXT("Tactical")) ? FCString::Atoi(*Kind.Right(1)) : 1;
 auto CheckResume = [this, &Kind, TacticalVersion](UDSimBotTrainingAlgorithmComponent* A, UDSimBotTrainingAlgorithmComponent* B)
 {
  A->UDSimBotTrainingAlgorithmComponent::StartEpisode(10);
  A->SetTrainingRandomSeed(6100);
  for (int32 I=0; I<17; ++I) A->SampleTrainingRandomForAutomation();
  const TCHAR* EpsilonName = (Kind==TEXT("Episodic") || Kind.StartsWith(TEXT("TacticalEpisodic"))) ? TEXT("CurrentEpsilon") : TEXT("Epsilon");
  auto* EpsilonProperty = FindFProperty<FFloatProperty>(A->GetClass(), EpsilonName);
  EpsilonProperty->SetPropertyValue_InContainer(A, 0.123f);
  const FString Folder=FPaths::ProjectSavedDir()/TEXT("CheckpointAutomation")/FGuid::NewGuid().ToString();
  const FString File=Folder/TEXT("original.json");
  TestTrue(TEXT("Atomic full checkpoint save"),A->SaveFullCheckpoint(File,TEXT("test-config-model-seed")));
  int32 Episode=0;
  TestFalse(TEXT("Wrong configuration rejected"),B->LoadFullCheckpoint(File,TEXT("wrong"),Episode));
  TestTrue(TEXT("Full checkpoint loads"),B->LoadFullCheckpoint(File,TEXT("test-config-model-seed"),Episode));
  if (Kind.StartsWith(TEXT("Tactical")))
  {
   const int32 OtherVersion = TacticalVersion == 1 ? 2 : 1;
   if (auto* TD = Cast<UDSimTDQLearningAlgorithmComponent>(B)) TestFalse(TEXT("TD rejects mismatched state encoding"), TD->SetTacticalStateEncodingVersion(OtherVersion));
   if (auto* Sarsa = Cast<UDSimSarsaAlgorithmComponent>(B)) TestFalse(TEXT("SARSA rejects mismatched state encoding"), Sarsa->SetTacticalStateEncodingVersion(OtherVersion));
   if (auto* DoubleQ = Cast<UDSimDoubleQLearningAlgorithmComponent>(B)) TestFalse(TEXT("Double Q rejects mismatched state encoding"), DoubleQ->SetTacticalStateEncodingVersion(OtherVersion));
   if (auto* Episodic = Cast<UDSimReinforcementLearningComp>(B)) TestFalse(TEXT("Episodic rejects mismatched state encoding"), Episodic->SetTacticalStateEncodingVersion(OtherVersion));
  }
  TestEqual(TEXT("Last committed episode restored"),Episode,10);
  TestEqual(TEXT("Epsilon restored"),EpsilonProperty->GetPropertyValue_InContainer(B),0.123f);
  TestTrue(TEXT("Roundtrip checkpoint saves"),B->SaveFullCheckpoint(Folder/TEXT("restored.json"),TEXT("test-config-model-seed")));
  FString Original,Restored;
  FFileHelper::LoadFileToString(Original,*File);
  FFileHelper::LoadFileToString(Restored,*(Folder/TEXT("restored.json")));
  TestEqual(TEXT("Q, both Double Q tables, replay and metadata roundtrip"),Restored,Original);
  for (int32 I=0;I<32;++I)
   TestEqual(TEXT("RNG continuation identical"),B->SampleTrainingRandomForAutomation(),A->SampleTrainingRandomForAutomation());
 };
 if (Kind==TEXT("Episodic"))
 {
  auto* A=NewObject<UDSimReinforcementLearningComp>(OwnerA);
  auto* B=NewObject<UDSimReinforcementLearningComp>(OwnerB);
  FDSimRLStateKey Key;
  A->FindOrAddState(Key); B->FindOrAddState(Key);
  A->Alpha=0.3f; A->bUseExperimentOutputFiles=true;
  FEpisodeStep Step; Step.Action=Action; Step.Reward=1.f; A->CurrentEpisode.Add(Step);
  A->OnEpisodeEnd();
  TestTrue(TEXT("Return updates Q from zero to 0.3"), FMath::IsNearlyEqual(A->FindStateByPacked(0)->FindAction(Action)->QValue,0.3f));
  TestEqual(TEXT("Other arena Q unchanged"), B->FindStateByPacked(0)->FindAction(Action)->QValue,0.f);
  CheckResume(A,B);
 }
 else if (Kind==TEXT("TD"))
 {
  auto* A=NewObject<UDSimTDQLearningAlgorithmComponent>(OwnerA);
  auto* B=NewObject<UDSimTDQLearningAlgorithmComponent>(OwnerB);
  FDSimTDQStateKey Key; A->FindOrAddState(Key); B->FindOrAddState(Key);
  A->ApplyTDUpdate(0,Action,1.f,nullptr,true);
  TestTrue(TEXT("Terminal TD update"),FMath::IsNearlyEqual(A->FindStateByPackedKey(0)->FindAction(Action)->QValue,0.3f));
  TestEqual(TEXT("Other arena Q unchanged"),B->FindStateByPackedKey(0)->FindAction(Action)->QValue,0.f);
  CheckResume(A,B);
 }
 else if (Kind==TEXT("SARSA"))
 {
  auto* A=NewObject<UDSimSarsaAlgorithmComponent>(OwnerA);
  auto* B=NewObject<UDSimSarsaAlgorithmComponent>(OwnerB);
  FDSimSarsaStateKey Key; A->FindOrAddState(Key); B->FindOrAddState(Key);
  A->ApplySarsaUpdate(0,Action,1.f,nullptr,EBotAction::None,true);
  TestTrue(TEXT("Terminal SARSA update"),FMath::IsNearlyEqual(A->FindStateByPackedKey(0)->FindAction(Action)->QValue,0.3f));
  TestEqual(TEXT("Other arena Q unchanged"),B->FindStateByPackedKey(0)->FindAction(Action)->QValue,0.f);
  CheckResume(A,B);
 }
 else if (Kind==TEXT("DoubleQ"))
 {
  auto* A=NewObject<UDSimDoubleQLearningAlgorithmComponent>(OwnerA);
  auto* B=NewObject<UDSimDoubleQLearningAlgorithmComponent>(OwnerB);
  FDSimDoubleQStateKey Key; A->EnsureStateInBothTables(Key); B->EnsureStateInBothTables(Key);
  A->SetTrainingRandomSeed(42); A->UpdateFirstTableProbability=1.f;
  A->ApplyDoubleQUpdate(0,Action,1.f,0,true);
  TestTrue(TEXT("Double Q updates table A"),FMath::IsNearlyEqual(A->QData.QTableA[0].FindAction(Action)->QValue,0.3f));
  TestEqual(TEXT("Evaluation table B unchanged"),A->QData.QTableB[0].FindAction(Action)->QValue,0.f);
  A->UpdateFirstTableProbability=0.f; A->ApplyDoubleQUpdate(0,Action,1.f,0,true);
  TestTrue(TEXT("Double Q updates table B"),FMath::IsNearlyEqual(A->QData.QTableB[0].FindAction(Action)->QValue,0.3f));
  TestEqual(TEXT("Other arena A unchanged"),B->QData.QTableA[0].FindAction(Action)->QValue,0.f);
  TestEqual(TEXT("Other arena B unchanged"),B->QData.QTableB[0].FindAction(Action)->QValue,0.f);
  CheckResume(A,B);
 }
 else if (Kind.StartsWith(TEXT("TacticalTD")))
 {
  auto* TD=NewObject<UDSimTDQLearningAlgorithmComponent>(OwnerA);
  TestTrue(TEXT("Enable fresh tactical state encoding"),TD->SetTacticalStateEncodingVersion(TacticalVersion));
  auto* Legacy=NewObject<UDSimTDQLearningAlgorithmComponent>(OwnerB);
  FDSimTDQStateKey LegacyKey; Legacy->FindOrAddState(LegacyKey);
  TestFalse(TEXT("Reject legacy state table as tactical"),Legacy->SetTacticalStateEncodingVersion(TacticalVersion));
  FDSimObservation Start; Start.SchemaVersion=2; Start.Values.Init(0.f,13); Start.Values[0]=0.2f;
  FDSimObservation Next=Start; Next.Values[0]=0.1f;
  int32 Packed=0;
  TestTrue(TEXT("Shared state encoding"),FDSimSynchronizedQCore::StateFromObservation(Start,Packed,TacticalVersion));
  EBotAction Selected=EBotAction::None;
  TestTrue(TEXT("Tactical action from recorded observation"),TD->SelectTacticalV1Action(Start,Selected));
  FDSimStepResult Result; Result.StartObservation=Start; Result.Observation=Next;
  Result.Action.DiscreteAction=Action; Result.Reward=1.f; Result.bTerminated=true;
  TestTrue(TEXT("Finalized tactical TD transition"),TD->ApplyTacticalV1Transition(Result));
  FDSimSynchronizedQCore Core;
  TestTrue(TEXT("Configure reference TD"),Core.ConfigureEpisodes({0},1,0.3f,0.95f));
  FDSimSyncQTransition Transition; Transition.PairIndex=0; Transition.EpisodeId=1; Transition.StepIndex=0;
  Transition.State=Packed; Transition.Action=Action; Transition.Reward=1.f; Transition.bTerminal=true;
  TestTrue(TEXT("Record reference"),Core.Record(Transition,1.0));
  TestTrue(TEXT("Complete reference episode"),Core.CompleteEpisode(0,1,2.0));
  TestTrue(TEXT("Commit reference"),Core.Synchronize(3.0));
  TestTrue(TEXT("TD equals synchronized TD"),FMath::IsNearlyEqual(
   TD->FindStateByPackedKey(Packed)->FindAction(Action)->QValue,Core.GetGlobalQ(Packed,Action),1e-7f));
  TestEqual(TEXT("Exactly one TD update"),TD->GetTacticalV1Updates(),int64(1));
  CheckResume(TD,NewObject<UDSimTDQLearningAlgorithmComponent>(OwnerB));
  TD->SetEvaluationOnly(true);
  TestTrue(TEXT("Frozen transition accepted"),TD->ApplyTacticalV1Transition(Result));
  TestEqual(TEXT("Frozen transition does not update"),TD->GetTacticalV1Updates(),int64(1));
 }
 else if (Kind.StartsWith(TEXT("TacticalSarsa")))
 {
  auto* Sarsa=NewObject<UDSimSarsaAlgorithmComponent>(OwnerA);
  TestTrue(TEXT("Enable fresh SARSA tactical encoding"),Sarsa->SetTacticalStateEncodingVersion(TacticalVersion));
  FDSimObservation Start; Start.SchemaVersion=2; Start.Values.Init(0.f,13); Start.Values[0]=0.2f;
  FDSimObservation Next=Start; Next.Values[0]=0.1f;
  int32 Packed=0;
  TestTrue(TEXT("SARSA uses shared state encoder"),FDSimSynchronizedQCore::StateFromObservation(Start,Packed,TacticalVersion));
  EBotAction NextAction=EBotAction::None;
  Sarsa->Epsilon=0.f;
  FDSimSarsaStateKey NextKey;
  TestTrue(TEXT("Encoded SARSA next state"),FDSimSynchronizedQCore::StateFromObservation(Next,NextKey.PackedKey,TacticalVersion));
  Sarsa->FindOrAddState(NextKey)->FindAction(Action)->QValue=0.5f;
  TestTrue(TEXT("Behavior next action selected"),Sarsa->SelectTacticalV1Action(Next,NextAction));
  TestEqual(TEXT("Next behavior action uses nonzero Q"),NextAction,Action);
  FDSimStepResult Result; Result.StartObservation=Start; Result.Observation=Next;
  Result.Action.DiscreteAction=Action; Result.Reward=1.f;
  TestTrue(TEXT("Nonterminal SARSA transition"),Sarsa->ApplyTacticalV1Transition(Result,NextAction));
  TestTrue(TEXT("SARSA bootstraps actual next behavior action"),FMath::IsNearlyEqual(
   Sarsa->FindStateByPackedKey(Packed)->FindAction(Action)->QValue,0.3f*(1.f+0.95f*0.5f),1e-6f));
  TestEqual(TEXT("One SARSA update"),Sarsa->GetTacticalV1Updates(),int64(1));
  Result.bTerminated=true;
  TestTrue(TEXT("Terminal SARSA transition"),Sarsa->ApplyTacticalV1Transition(Result,EBotAction::None));
  TestEqual(TEXT("Terminal SARSA update counted"),Sarsa->GetTacticalV1Updates(),int64(2));
  CheckResume(Sarsa,NewObject<UDSimSarsaAlgorithmComponent>(OwnerB));
  Sarsa->SetEvaluationOnly(true);
  TestTrue(TEXT("Frozen SARSA accepts transition"),Sarsa->ApplyTacticalV1Transition(Result,EBotAction::None));
  TestEqual(TEXT("Frozen SARSA has no update"),Sarsa->GetTacticalV1Updates(),int64(2));
 }
 else if (Kind.StartsWith(TEXT("TacticalDoubleQ")))
 {
  auto* DoubleQ=NewObject<UDSimDoubleQLearningAlgorithmComponent>(OwnerA);
  TestTrue(TEXT("Enable fresh Double Q tactical encoding"),DoubleQ->SetTacticalStateEncodingVersion(TacticalVersion));
  FDSimObservation Obs; Obs.SchemaVersion=2; Obs.Values.Init(0.f,13); Obs.Values[0]=0.2f;
  int32 Packed=0;
  TestTrue(TEXT("Double Q uses shared state encoder"),FDSimSynchronizedQCore::StateFromObservation(Obs,Packed,TacticalVersion));
  EBotAction Selected=EBotAction::None;
  TestTrue(TEXT("Combined-table behavior action"),DoubleQ->SelectTacticalV1Action(Obs,Selected));
  DoubleQ->UpdateFirstTableProbability=1.f;
  FDSimStepResult Result; Result.StartObservation=Obs; Result.Observation=Obs;
  Result.Action.DiscreteAction=Action; Result.Reward=1.f; Result.bTerminated=true;
  TestTrue(TEXT("First tactical Double Q transition"),DoubleQ->ApplyTacticalV1Transition(Result));
  const int32 IndexA=*DoubleQ->StateIndexByPackedKeyA.Find(Packed);
  const int32 IndexB=*DoubleQ->StateIndexByPackedKeyB.Find(Packed);
  TestTrue(TEXT("Only table A changed"),FMath::IsNearlyEqual(DoubleQ->QData.QTableA[IndexA].FindAction(Action)->QValue,0.3f));
  TestEqual(TEXT("Table B unchanged"),DoubleQ->QData.QTableB[IndexB].FindAction(Action)->QValue,0.f);
  DoubleQ->UpdateFirstTableProbability=0.f;
  TestTrue(TEXT("Second tactical Double Q transition"),DoubleQ->ApplyTacticalV1Transition(Result));
  TestTrue(TEXT("Table B updated independently"),FMath::IsNearlyEqual(DoubleQ->QData.QTableB[IndexB].FindAction(Action)->QValue,0.3f));
  DoubleQ->QData.QTableB[IndexB].FindAction(Action)->QValue=0.8f;
  DoubleQ->UpdateFirstTableProbability=1.f;
  Result.bTerminated=false; Result.Reward=0.f;
  TestTrue(TEXT("Nonterminal cross-table update"),DoubleQ->ApplyTacticalV1Transition(Result));
  TestTrue(TEXT("Other table evaluates selected action"),FMath::IsNearlyEqual(
   DoubleQ->QData.QTableA[IndexA].FindAction(Action)->QValue,0.3f+0.3f*(0.95f*0.8f-0.3f),1e-6f));
  CheckResume(DoubleQ,NewObject<UDSimDoubleQLearningAlgorithmComponent>(OwnerB));
  DoubleQ->SetEvaluationOnly(true);
  TestTrue(TEXT("Frozen Double Q accepts transition"),DoubleQ->ApplyTacticalV1Transition(Result));
  TestEqual(TEXT("Frozen Double Q has no update"),DoubleQ->GetTacticalV1Updates(),int64(3));
 }
 else if (Kind.StartsWith(TEXT("TacticalEpisodic")))
 {
  auto* Episodic=NewObject<UDSimReinforcementLearningComp>(OwnerA);
  TestTrue(TEXT("Enable fresh return learner tactical encoding"),Episodic->SetTacticalStateEncodingVersion(TacticalVersion));
  FDSimObservation Obs; Obs.SchemaVersion=2; Obs.Values.Init(0.f,13); Obs.Values[0]=0.2f;
  int32 Packed=0;
  TestTrue(TEXT("Return learner shared state encoder"),FDSimSynchronizedQCore::StateFromObservation(Obs,Packed,TacticalVersion));
  FDSimStepResult Result; Result.StartObservation=Obs; Result.Observation=Obs;
  Result.Action.DiscreteAction=Action; Result.Reward=1.f;
  TestTrue(TEXT("First finalized return transition"),Episodic->ApplyTacticalV1Transition(Result));
  Result.Reward=2.f; Result.bTerminated=true;
  TestTrue(TEXT("Natural terminal return transition"),Episodic->ApplyTacticalV1Transition(Result));
  TestEqual(TEXT("Chronological episode buffer"),Episodic->CurrentEpisode.Num(),2);
  TestEqual(TEXT("No TD update before terminal"),Episodic->FindStateByPacked(Packed)->FindAction(Action)->QValue,0.f);
  Episodic->EndEpisode(EDSimEpisodeFinishReason::GoalReached);
  TestEqual(TEXT("Two return updates at natural terminal"),Episodic->GetTacticalV1Updates(),int64(2));
  TestTrue(TEXT("Historical return clamp retained"),FMath::Abs(Episodic->FindStateByPacked(Packed)->FindAction(Action)->QValue)<=1.f);
  TestTrue(TEXT("Backward returns then historical clamp"),FMath::IsNearlyEqual(
   Episodic->FindStateByPacked(Packed)->FindAction(Action)->QValue,1.f));
  CheckResume(Episodic,NewObject<UDSimReinforcementLearningComp>(OwnerB));
 }
 return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimCoverRewardTest,"DSim.Agent.CoverRewardOnce",
 EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FDSimCoverRewardTest::RunTest(const FString&)
{
 UWorld* World=UWorld::CreateWorld(EWorldType::Game,false);
 ADSimCharacter* Bot=World->SpawnActor<ADSimCharacter>();
 ADSimCoverActor* Cover=World->SpawnActor<ADSimCoverActor>();
 auto* Agent=NewObject<UDSimBotAgentComponent>(Bot);
 auto* Backend=NewObject<UDSimTestPolicyBackend>(Agent);
 Agent->SetPolicyBackend(Backend); Agent->SetRewardSchemaVersion(2);
 FDSimStepId Id; Id.EpisodeId=1; Agent->BeginEpisode(Id,nullptr);
 FDSimAction Action; Action.DiscreteAction=EBotAction::TowardCover;
 for(int32 Pass=0;Pass<2;++Pass)
 {
  Bot->SetActorLocation(FVector(1000,0,0));
  TestTrue(TEXT("Cover action accepted"),Agent->SubmitAction(Action));
  Agent->CoverTarget=Cover;
  Bot->SetActorLocation(Cover->GetActorLocation());
  TestTrue(TEXT("Cover transition completed"),Agent->CompleteTransition());
  FDSimStepResult Result; TestTrue(TEXT("Transition present"),Agent->DequeueTransition(Result));
  TestEqual(TEXT("Cover event only on first arrival"),Result.bCoverReached,Pass==0);
  TestTrue(TEXT("Bonus only once"),FMath::IsNearlyEqual(Result.Reward,Pass==0?0.1f:0.f));
 }
 Agent->FinishEpisode(EDSimEpisodeFinishReason::Timeout);
 Id.EpisodeId=2; Agent->BeginEpisode(Id,nullptr);
 TestFalse(TEXT("Reset clears reached flag"),Agent->WasCoverReached());
 TestFalse(TEXT("Reset clears bonus latch"),Agent->bCoverRewardIssued);
 World->DestroyWorld(false); return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimAllBackendRngTest,"DSim.Learning.SeededRng",
 EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FDSimAllBackendRngTest::RunTest(const FString&)
{
 UClass* Classes[]={UDSimReinforcementLearningComp::StaticClass(),UDSimTDQLearningAlgorithmComponent::StaticClass(),
  UDSimSarsaAlgorithmComponent::StaticClass(),UDSimDoubleQLearningAlgorithmComponent::StaticClass()};
 for(UClass* Class:Classes)
 {
  auto* A=NewObject<UDSimBotTrainingAlgorithmComponent>(NewObject<AActor>(),Class);
  auto* B=NewObject<UDSimBotTrainingAlgorithmComponent>(NewObject<AActor>(),Class);
  A->SetTrainingRandomSeed(6789); B->SetTrainingRandomSeed(6789);
  TArray<float> Expected;
  for(int32 I=0;I<16;++I) Expected.Add(A->SampleTrainingRandomForAutomation());
  for(int32 I=0;I<16;++I)
  {
   A->SampleTrainingRandomForAutomation();
   TestEqual(TEXT("Independent stream replays despite other arena draws"),B->SampleTrainingRandomForAutomation(),Expected[I]);
  }
 }
 return true;
}
#endif
