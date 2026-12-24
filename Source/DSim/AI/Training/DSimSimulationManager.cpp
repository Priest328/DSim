#include "DSim/AI/Training/DSimSimulationManager.h"
#include "ProfilingDebugging/CpuProfilerTrace.h"

#include "BehaviorTree/BehaviorTreeComponent.h"
#include "BehaviorTree/BTNode.h"
#include "Components/StateTreeComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "PhysicsEngine/PhysicsSettings.h"
#include "PhysicsEngine/BodySetup.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "BrainComponent.h"
#include "DSim/AI/DSimCharacterAIController.h"
#include "DSim/AI/ML/DSimReinforcementLearningComp.h"
#include "DSim/AI/ML/DSimReinforcementLearningConfig.h"
#include "DSim/AI/ML/DSimDoubleQLearningAlgorithmComponent.h"
#include "DSim/AI/ML/DSimDoubleQLearningAlgorithmConfig.h"
#include "DSim/AI/ML/DSimTDQLearningAlgorithmComponent.h"
#include "DSim/AI/ML/DSimSarsaAlgorithmComponent.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSim/AI/Training/DSimPythonPolicyBackend.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/Actors/DSimGoalActor.h"
#include "DSim/Actors/DSimCoverActor.h"
#include "NavigationSystem.h"
#include "NavigationPath.h"
#include "DSim/Character/Drone/Components/DSimDroneTelemetryComponent.h"
#include "GameFramework/MovementComponent.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/Paths.h"
#include "Misc/CommandLine.h"
#include "Misc/App.h"
#include "Misc/Parse.h"
#include "Misc/OutputDeviceRedirector.h"
#include "HAL/PlatformMemory.h"
#include "HAL/PlatformTime.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Dom/JsonObject.h"
#include "JsonObjectConverter.h"
#include "HAL/PlatformProcess.h"
#include "EngineUtils.h"
#include "Trace/Trace.h"
#include "Misc/OutputDeviceRedirector.h"
#include "Misc/SecureHash.h"
#include "Misc/FeedbackContext.h"
#include "UObject/UObjectIterator.h"
#include <limits>
#if PLATFORM_WINDOWS
#include "Windows/WindowsHWrapper.h"
static double DSimProcessCpuSeconds()
{
	FILETIME Created, Exited, Kernel, User;
	if (!::GetProcessTimes(::GetCurrentProcess(), &Created, &Exited, &Kernel, &User)) return -1.0;
	ULARGE_INTEGER K, U;
	K.LowPart = Kernel.dwLowDateTime; K.HighPart = Kernel.dwHighDateTime;
	U.LowPart = User.dwLowDateTime; U.HighPart = User.dwHighDateTime;
	return (K.QuadPart + U.QuadPart) * 1e-7;
}
#endif
#if WITH_EDITOR
#include "OutputLogModule.h"
#include "Modules/ModuleManager.h"
#endif

static bool DSimTacticalTabularEnabled()
{
	return FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularTDV1")) ||
		FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularSarsaV1")) ||
		FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularDoubleQV1")) ||
		FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularEpisodicV1"));
}

ADSimSimulationManager::ADSimSimulationManager()
{
	PrimaryActorTick.bCanEverTick = true;
}

void ADSimSimulationManager::ApplyEditorDemoPreset()
{
	if (EditorDemoMode == EDSimEditorDemoMode::Disabled) return;
	const bool bShared = EditorDemoMode == EDSimEditorDemoMode::SharedQ || EditorDemoMode == EDSimEditorDemoMode::FrozenSharedQ;
	const int32 Count = EditorDemoMode == EDSimEditorDemoMode::FourIndependent ? 4 :
		EditorDemoMode == EDSimEditorDemoMode::SingleIndependent || EditorDemoMode == EDSimEditorDemoMode::FrozenSharedQ ? 1 : EditorDemoSharedArenaCount;
	if ((Count != 1 && Count != 2 && Count != 4) || PairConfigs.Num() < Count ||
		EditorDemoEpisodesPerArena < 1 || EditorDemoEpisodesPerArena > 5 ||
		EditorDemoSyncEpisodes < 1 || EditorDemoSyncEpisodes > EditorDemoEpisodesPerArena ||
		EditorDemoFixedFPS < 30 || EditorDemoFixedFPS > 120 ||
		!FMath::IsFinite(EditorDemoTimeScale) || EditorDemoTimeScale < 0.1f || EditorDemoTimeScale > 4.f ||
		(EditorDemoClock != EDSimEditorDemoClock::Ordinary && !FMath::IsNearlyEqual(EditorDemoTimeScale, 1.f)) ||
		!FMath::IsFinite(EditorDemoAlpha) || EditorDemoAlpha < 0.f || EditorDemoAlpha > 1.f ||
		!FMath::IsFinite(EditorDemoGamma) || EditorDemoGamma < 0.f || EditorDemoGamma > 1.f ||
		!FMath::IsFinite(EditorDemoEpsilon) || EditorDemoEpsilon < 0.f || EditorDemoEpsilon > 1.f ||
		(EditorDemoQStateVersion != 1 && EditorDemoQStateVersion != 2) ||
		(EditorDemoMode == EDSimEditorDemoMode::FrozenSharedQ && !FPaths::FileExists(EditorDemoFrozenSharedQCheckpoint)))
	{
		UE_LOG(LogTemp, Error, TEXT("[EditorDemo] Invalid arena count, clock, learning settings or frozen checkpoint"));
		return;
	}
	if (EditorDemoMode == EDSimEditorDemoMode::FourIndependent &&
		(PairConfigs[0].AlgorithmClass != UDSimReinforcementLearningComp::StaticClass() ||
		 PairConfigs[1].AlgorithmClass != UDSimTDQLearningAlgorithmComponent::StaticClass() ||
		 PairConfigs[2].AlgorithmClass != UDSimSarsaAlgorithmComponent::StaticClass() ||
		 PairConfigs[3].AlgorithmClass != UDSimDoubleQLearningAlgorithmComponent::StaticClass()))
	{
		UE_LOG(LogTemp, Error, TEXT("[EditorDemo] FourIndependent requires map PairConfigs in Episodic/TD/SARSA/Double-Q order"));
		return;
	}
	for (int32 I = 0; I < Count; ++I)
	{
		if (!IsValid(PairConfigs[I].Bot) || !IsValid(PairConfigs[I].Drone))
		{
			UE_LOG(LogTemp, Error, TEXT("[EditorDemo] Pair %d is missing a bot or drone"), I);
			return;
		}
	}
	// The Details button validates the preset without dirtying the frozen map.
	// BeginPlay applies the configuration to the transient game-world manager.
	if (!GetWorld() || !GetWorld()->IsGameWorld())
	{
		UE_LOG(LogTemp, Display, TEXT("[EditorDemo] Preset validated; configuration will be applied in PIE/Standalone"));
		return;
	}
	for (int32 I = 0; I < PairConfigs.Num(); ++I)
	{
		auto& Pair = PairConfigs[I];
		Pair.bEnabled = I < Count;
		if (!Pair.bEnabled) continue;
		Pair.EpisodesCount = EditorDemoEpisodesPerArena;
		Pair.bGymControlled = false;
		Pair.bLoadInitialTrainingFileOnExperimentStart = false;
		Pair.InitialTrainingFile.Empty();
		Pair.bSaveTrainingDataAfterEachEpisode = !bShared;
		if (bShared)
		{
			Pair.PolicyBackendClass = UDSimSynchronizedQPolicyBackend::StaticClass();
			Pair.ObservationVersion = 2;
			Pair.RewardSchemaVersion = 2;
			Pair.bStableCover = true;
		}
		else Pair.PolicyBackendClass = nullptr;
	}
	bStartOnBeginPlay = true;
	bEditorDemoApplied = true;
	UE_LOG(LogTemp, Display, TEXT("[EditorDemo] mode=%d arenas=%d episodes_per_arena=%d clock=%d fps=%d"),
		static_cast<int32>(EditorDemoMode), Count, EditorDemoEpisodesPerArena, static_cast<int32>(EditorDemoClock), EditorDemoFixedFPS);
}

void ADSimSimulationManager::ApplyEditorDemoClock()
{
	if (!bEditorDemoApplied || bEditorDemoClockApplied || !GEngine || !GetWorld()) return;
	if (EditorDemoClock == EDSimEditorDemoClock::UncappedFixedStep && GetWorld()->WorldType == EWorldType::PIE)
	{
		UE_LOG(LogTemp, Error, TEXT("[EditorDemo] Uncapped fixed step is Standalone-only; it cannot change the PIE editor clock"));
		return;
	}
	bPreviousUseFixedFrameRate = GEngine->bUseFixedFrameRate;
	PreviousFixedFrameRate = GEngine->FixedFrameRate;
	bPreviousUseFixedTimeStep = FApp::UseFixedTimeStep();
	PreviousFixedDeltaTime = FApp::GetFixedDeltaTime();
	PreviousWorldTimeDilation = GetWorld()->GetWorldSettings()->TimeDilation;
	if (EditorDemoClock == EDSimEditorDemoClock::PacedFixedStep)
	{
		GEngine->bUseFixedFrameRate = true;
		GEngine->FixedFrameRate = static_cast<float>(EditorDemoFixedFPS);
	}
	else if (EditorDemoClock == EDSimEditorDemoClock::UncappedFixedStep)
	{
		GEngine->bUseFixedFrameRate = false;
		FApp::SetUseFixedTimeStep(true);
		FApp::SetFixedDeltaTime(1.0 / EditorDemoFixedFPS);
	}
	UGameplayStatics::SetGlobalTimeDilation(GetWorld(), EditorDemoTimeScale);
	bEditorDemoClockApplied = true;
}

void ADSimSimulationManager::RestoreEditorDemoClock()
{
	if (!bEditorDemoClockApplied) return;
	if (GEngine)
	{
		GEngine->bUseFixedFrameRate = bPreviousUseFixedFrameRate;
		GEngine->FixedFrameRate = PreviousFixedFrameRate;
	}
	FApp::SetUseFixedTimeStep(bPreviousUseFixedTimeStep);
	FApp::SetFixedDeltaTime(PreviousFixedDeltaTime);
	if (GetWorld()) UGameplayStatics::SetGlobalTimeDilation(GetWorld(), PreviousWorldTimeDilation);
	bEditorDemoClockApplied = false;
	UE_LOG(LogTemp, Display, TEXT("[EditorDemo] Restored engine and world clock"));
}

void ADSimSimulationManager::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (ExperimentState == EDSimExperimentState::Running) StopExperiment();
	RestoreEditorDemoClock();
	Super::EndPlay(EndPlayReason);
}

void ADSimSimulationManager::BeginPlay()
{
	Super::BeginPlay();
	FString DemoOverride;
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimEditorDemoMode="), DemoOverride))
	{
		if (DemoOverride == TEXT("SingleIndependent")) EditorDemoMode = EDSimEditorDemoMode::SingleIndependent;
		else if (DemoOverride == TEXT("FourIndependent")) EditorDemoMode = EDSimEditorDemoMode::FourIndependent;
		else if (DemoOverride == TEXT("SharedQ")) EditorDemoMode = EDSimEditorDemoMode::SharedQ;
		else if (DemoOverride == TEXT("FrozenSharedQ")) EditorDemoMode = EDSimEditorDemoMode::FrozenSharedQ;
		else UE_LOG(LogTemp, Fatal, TEXT("[EditorDemo] Unknown mode %s"), *DemoOverride);
	}
	FString DemoClockOverride;
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimEditorDemoClock="), DemoClockOverride))
	{
		if (DemoClockOverride == TEXT("Paced")) EditorDemoClock = EDSimEditorDemoClock::PacedFixedStep;
		else if (DemoClockOverride == TEXT("Uncapped")) EditorDemoClock = EDSimEditorDemoClock::UncappedFixedStep;
		else if (DemoClockOverride == TEXT("Ordinary")) EditorDemoClock = EDSimEditorDemoClock::Ordinary;
		else UE_LOG(LogTemp, Fatal, TEXT("[EditorDemo] Unknown clock %s"), *DemoClockOverride);
	}
	FParse::Value(FCommandLine::Get(), TEXT("DSimEditorDemoArenaCount="), EditorDemoSharedArenaCount);
	FParse::Value(FCommandLine::Get(), TEXT("DSimEditorDemoEpisodesPerArena="), EditorDemoEpisodesPerArena);
	FParse::Value(FCommandLine::Get(), TEXT("DSimEditorDemoSyncEpisodes="), EditorDemoSyncEpisodes);
	FParse::Value(FCommandLine::Get(), TEXT("DSimEditorDemoCheckpoint="), EditorDemoFrozenSharedQCheckpoint);
	if (EditorDemoMode != EDSimEditorDemoMode::Disabled)
	{
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimSharedQLearner")) ||
			FParse::Value(FCommandLine::Get(), TEXT("DSimBenchmarkArenas="), BenchmarkArenaCount) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimAllPairsRL")) ||
			FParse::Param(FCommandLine::Get(), TEXT("UseFixedTimeStep")) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularTDV1")) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularSarsaV1")) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularDoubleQV1")) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularEpisodicV1")))
			UE_LOG(LogTemp, Fatal, TEXT("[EditorDemo] Do not combine manager preset with legacy Shared-Q/benchmark flags"));
		ApplyEditorDemoPreset();
		if (!bEditorDemoApplied) UE_LOG(LogTemp, Fatal, TEXT("[EditorDemo] Preset rejected"));
	}
	int32 PacedFPS = 0;
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimFixedPacedFPS="), PacedFPS))
	{
		if (PacedFPS < 1 || PacedFPS > 240 || FApp::UseFixedTimeStep() || !GEngine)
			UE_LOG(LogTemp, Fatal, TEXT("[FixedClock] Paced mode requires 1..240 FPS, an engine, and no -UseFixedTimeStep"));
		GEngine->bUseFixedFrameRate = true;
		GEngine->FixedFrameRate = static_cast<float>(PacedFPS);
		UE_LOG(LogTemp, Display, TEXT("[FixedClock] UE fixed-frame-rate pacing enabled at %d FPS"), PacedFPS);
	}
	FParse::Value(FCommandLine::Get(), TEXT("DSimBenchmarkArenas="), BenchmarkArenaCount);
	if (BenchmarkArenaCount != 0)
	{
		if (BenchmarkArenaCount < 1 || BenchmarkArenaCount > 16 || PairConfigs.Num() < BenchmarkArenaCount ||
			(!FParse::Param(FCommandLine::Get(), TEXT("DSimAllPairsRL")) &&
			 !DSimTacticalTabularEnabled()))
			UE_LOG(LogTemp, Fatal, TEXT("[Benchmark] Requested %d arenas; configured pairs=%d; supported range=1..16. Existing physical pairs and AllPairsRL are required."), BenchmarkArenaCount, PairConfigs.Num());
		for (int32 I=0; I<PairConfigs.Num(); ++I)
		{
			PairConfigs[I].bEnabled = I < BenchmarkArenaCount;
			PairConfigs[I].ArenaId = I;
			PairConfigs[I].OutputName = FString::Printf(TEXT("Benchmark_%02d"), I);
			PairConfigs[I].DroneMode = PairConfigs[0].DroneMode;
			PairConfigs[I].EpisodeTimeoutSeconds = 65.f;
			PairConfigs[I].StateRepresentationMode = EDSimStateRepresentationMode::TwoD;
		}
	}
	if (bEditorDemoApplied &&
		(EditorDemoMode == EDSimEditorDemoMode::SharedQ || EditorDemoMode == EDSimEditorDemoMode::FrozenSharedQ))
		BenchmarkArenaCount = EditorDemoMode == EDSimEditorDemoMode::FrozenSharedQ ? 1 : EditorDemoSharedArenaCount;
	bMemoryAudit = FParse::Param(FCommandLine::Get(), TEXT("DSimMemoryAudit"));
	FParse::Value(FCommandLine::Get(), TEXT("DSimMemoryHeadroomGB="), MemoryHeadroomGB);
	FParse::Value(FCommandLine::Get(), TEXT("DSimProcessCommitLimitGB="), ProcessCommitLimitGB);
#if WITH_EDITOR
	if (bMemoryAudit || FParse::Param(FCommandLine::Get(), TEXT("DSimSuspendOutputLogHistory")))
	{
		auto* OutputLog = FModuleManager::GetModulePtr<FOutputLogModule>(TEXT("OutputLog"));
		const bool bSuspend = FParse::Param(FCommandLine::Get(), TEXT("DSimSuspendOutputLogHistory"));
		if (OutputLog && bSuspend) OutputLog->SuspendGlobalLog();
		UE_LOG(LogTemp, Display, TEXT("[MemoryAudit] OutputLogLoaded=%d HistorySuspended=%d"), OutputLog != nullptr, OutputLog && bSuspend);
	}
#endif

	// Optional command-line limits for isolated smoke runs; editor settings stay unchanged.
	int32 PairLimit = 0;
	int32 EpisodeLimit = 0;
	int32 RunIdOverride = 0;
	float PolicyTimeoutOverride = 0.0f;
	int32 ObservationVersionOverride = 0;
	int32 RewardVersionOverride = 0;
	FString RewardPairList, CoverPairList;
	FParse::Value(FCommandLine::Get(), TEXT("DSimRewardSchemaVersion="), RewardVersionOverride);
	FParse::Value(FCommandLine::Get(), TEXT("DSimRewardPairs="), RewardPairList, false);
	FParse::Value(FCommandLine::Get(), TEXT("DSimStableCoverPairs="), CoverPairList, false);
	if (RewardVersionOverride != 0 && RewardVersionOverride != 1 && RewardVersionOverride != 2)
		UE_LOG(LogTemp, Fatal, TEXT("[Reward] Unsupported schema version %d"), RewardVersionOverride);
	if (RewardVersionOverride != 0 && RewardPairList.IsEmpty())
		UE_LOG(LogTemp, Fatal, TEXT("[Reward] DSimRewardPairs is required for a reward override"));
	const auto ParsePairScope = [this](const FString& List, const TCHAR* Label)
	{
		TSet<int32> Result;
		if (List.IsEmpty()) return Result;
		TArray<FString> Tokens;
		List.ParseIntoArray(Tokens, TEXT(","), true);
		for (const FString& Token : Tokens)
		{
			if (!Token.IsNumeric() || !PairConfigs.IsValidIndex(FCString::Atoi(*Token)))
				UE_LOG(LogTemp, Fatal, TEXT("[%s] Invalid pair index '%s'"), Label, *Token);
			Result.Add(FCString::Atoi(*Token));
		}
		return Result;
	};
	const TSet<int32> RewardPairs = ParsePairScope(RewardPairList, TEXT("Reward"));
	const TSet<int32> CoverPairs = ParsePairScope(CoverPairList, TEXT("StableCover"));
	FString PolicyUrlOverride;
	FParse::Value(FCommandLine::Get(), TEXT("DSimPolicyUrl="), PolicyUrlOverride);
	FParse::Value(FCommandLine::Get(), TEXT("DSimPairLimit="), PairLimit);
	bParallelSeedInterleave = bEditorDemoApplied || FParse::Param(FCommandLine::Get(), TEXT("DSimParallelSeedInterleave"));
	FParse::Value(FCommandLine::Get(), TEXT("DSimIndependentReferenceArenaCount="), IndependentReferenceArenaCount);
	if (IndependentReferenceArenaCount != 0 &&
		(!bEditorDemoApplied || EditorDemoMode != EDSimEditorDemoMode::FourIndependent || IndependentReferenceArenaCount != 4))
		UE_LOG(LogTemp, Fatal, TEXT("[IndependentBenchmark] Reference seed layout requires FourIndependent with four configured pairs"));
	bSeedTrainingRng = bEditorDemoApplied || FParse::Param(FCommandLine::Get(), TEXT("DSimSeedTrainingRng"));
	bPerformanceMonitoringEnabled = !FParse::Param(FCommandLine::Get(), TEXT("DSimDisablePerformanceMonitoring"));
	const bool bEditorFrozen = bEditorDemoApplied && EditorDemoMode == EDSimEditorDemoMode::FrozenSharedQ;
	const bool bEvaluationOnly = bEditorFrozen || FParse::Param(FCommandLine::Get(), TEXT("DSimEvaluationOnly"));
	FString EvaluationTable = bEditorFrozen ? EditorDemoFrozenSharedQCheckpoint : FString();
	if (bEvaluationOnly && ((!bEditorFrozen && !FParse::Value(FCommandLine::Get(), TEXT("DSimEvaluationTable="), EvaluationTable)) ||
		!FPaths::FileExists(EvaluationTable) || FParse::Param(FCommandLine::Get(), TEXT("DSimFreshTraining"))))
		UE_LOG(LogTemp, Fatal, TEXT("[Evaluation] Existing DSimEvaluationTable is required; fresh training must be disabled"));
	int32 OnlyPair = INDEX_NONE;
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimOnlyPair="), OnlyPair) && !PairConfigs.IsValidIndex(OnlyPair))
		UE_LOG(LogTemp, Fatal, TEXT("[SimManager] Invalid DSimOnlyPair=%d"), OnlyPair);
	if (bEditorFrozen) OnlyPair = 0;
	if (bEvaluationOnly && OnlyPair == INDEX_NONE)
		UE_LOG(LogTemp, Fatal, TEXT("[Evaluation] DSimOnlyPair is required"));
	FParse::Value(FCommandLine::Get(), TEXT("DSimEpisodeLimit="), EpisodeLimit);
	FParse::Value(FCommandLine::Get(), TEXT("DSimPolicyResponseTimeout="), PolicyTimeoutOverride);
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimObservationVersion="), ObservationVersionOverride) &&
		ObservationVersionOverride != 1 && ObservationVersionOverride != 2)
		UE_LOG(LogTemp, Fatal, TEXT("[Observation] Unsupported version %d"), ObservationVersionOverride);
	bScenarioSeedOverride = FParse::Value(FCommandLine::Get(), TEXT("DSimScenarioSeed="), ScenarioSeedBase);
	bUseScenarioSeed = bScenarioSeedOverride || FParse::Param(FCommandLine::Get(), TEXT("DSimControlledSeed"));
	if (bEditorDemoApplied && !bScenarioSeedOverride)
	{
		ScenarioSeedBase = EditorDemoSeed;
		bScenarioSeedOverride = true;
		bUseScenarioSeed = true;
	}
	FParse::Value(FCommandLine::Get(), TEXT("DSimScenarioJitter="), ScenarioJitter);
	ScenarioJitter = FMath::Max(0.0f, ScenarioJitter);
	FParse::Value(FCommandLine::Get(), TEXT("DSimDifficulty="), ScenarioDifficulty);
	if (!ScenarioDifficulty.IsEmpty())
	{
		FString PairList;
		if (!FParse::Value(FCommandLine::Get(), TEXT("DSimDifficultyPairs="), PairList, false) || PairList.IsEmpty())
			UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] DSimDifficultyPairs is required when a profile is selected"));
		TArray<FString> Tokens;
		PairList.ParseIntoArray(Tokens, TEXT(","), true);
		if (Tokens.IsEmpty()) UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] No target pairs specified"));
		for (const FString& Token : Tokens)
		{
			if (!Token.IsNumeric() || FCString::Atoi(*Token) < 0 || !PairConfigs.IsValidIndex(FCString::Atoi(*Token)))
				UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] Invalid pair index '%s'"), *Token);
			ScenarioDifficultyPairs.Add(FCString::Atoi(*Token));
		}
	}
	bScenarioDroneOffsetOverride = FParse::Value(FCommandLine::Get(), TEXT("DSimDifficultyDroneOffsetX="), ScenarioDroneOffsetX);
	if (!ScenarioDifficulty.IsEmpty() && !ScenarioDifficulty.Equals(TEXT("Easy"), ESearchCase::IgnoreCase) &&
		!ScenarioDifficulty.Equals(TEXT("Medium"), ESearchCase::IgnoreCase) &&
		!ScenarioDifficulty.Equals(TEXT("Hard"), ESearchCase::IgnoreCase) &&
		!ScenarioDifficulty.Equals(TEXT("CoverTest"), ESearchCase::IgnoreCase))
	{
		UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] Unknown profile %s"), *ScenarioDifficulty);
	}
	if (ScenarioDifficulty.Equals(TEXT("CoverTest"), ESearchCase::IgnoreCase) && ScenarioJitter > 0.0f)
		UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] CoverTest rejects drone spawn jitter; use seeded goal lanes with -DSimScenarioJitter=0"));
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimRunId="), RunIdOverride) && RunIdOverride > 0)
	{
		RunId = RunIdOverride;
	}
	// Copy only the algorithm and its config; retain pair 0 geometry, actors and timeout.
	int32 AlgorithmSource = INDEX_NONE;
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimPair0AlgorithmSource="), AlgorithmSource))
	{
		if (!PairConfigs.IsValidIndex(AlgorithmSource) || !PairConfigs[AlgorithmSource].AlgorithmConfig ||
			!PairConfigs[AlgorithmSource].AlgorithmClass)
			UE_LOG(LogTemp, Fatal, TEXT("[AlgorithmOverride] Invalid source pair %d"), AlgorithmSource);
		PairConfigs[0].AlgorithmClass = PairConfigs[AlgorithmSource].AlgorithmClass;
		PairConfigs[0].AlgorithmConfig = DuplicateObject(PairConfigs[AlgorithmSource].AlgorithmConfig, this);
		UE_LOG(LogTemp, Display, TEXT("[AlgorithmOverride] pair=0 source=%d class=%s config=%s timeout=%.3f"),
			AlgorithmSource, *PairConfigs[0].AlgorithmClass->GetName(),
			*PairConfigs[0].AlgorithmConfig->GetClass()->GetName(), PairConfigs[0].EpisodeTimeoutSeconds);
	}
	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimAllPairsRL")))
		{
			PairConfigs[PairIndex].AlgorithmClass = UDSimReinforcementLearningComp::StaticClass();
			PairConfigs[PairIndex].AlgorithmConfig = NewObject<UDSimReinforcementLearningConfig>(this);
		}
		if (PairIndex == 0 && FParse::Param(FCommandLine::Get(), TEXT("DSimPair0DoubleQ")))
		{
			UDSimDoubleQLearningAlgorithmConfig* Template = nullptr;
			for (const FDSimExperimentPairConfig& Candidate : PairConfigs)
				if (auto* Existing = Cast<UDSimDoubleQLearningAlgorithmConfig>(Candidate.AlgorithmConfig))
				{ Template = Existing; break; }
			PairConfigs[PairIndex].AlgorithmClass = UDSimDoubleQLearningAlgorithmComponent::StaticClass();
			PairConfigs[PairIndex].AlgorithmConfig = Template
				? DuplicateObject<UDSimDoubleQLearningAlgorithmConfig>(Template, this)
				: NewObject<UDSimDoubleQLearningAlgorithmConfig>(this);
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimPythonPolicy")))
		{
			PairConfigs[PairIndex].PolicyBackendClass = UDSimPythonPolicyBackend::StaticClass();
			if (!PolicyUrlOverride.IsEmpty()) PairConfigs[PairIndex].PolicyServerUrl = PolicyUrlOverride;
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimGymControlled")))
		{
			PairConfigs[PairIndex].bGymControlled = true;
		}
		if (PolicyTimeoutOverride > 0.0f)
		{
			PairConfigs[PairIndex].PolicyResponseTimeoutSeconds = PolicyTimeoutOverride;
		}
		if (ObservationVersionOverride > 0 && (ScenarioDifficulty.IsEmpty() || ScenarioDifficultyPairs.Contains(PairIndex)))
			PairConfigs[PairIndex].ObservationVersion = ObservationVersionOverride;
		if (RewardVersionOverride > 0 && RewardPairs.Contains(PairIndex))
			PairConfigs[PairIndex].RewardSchemaVersion = RewardVersionOverride;
		if (CoverPairs.Contains(PairIndex) ||
			(ScenarioDifficulty.Equals(TEXT("CoverTest"), ESearchCase::IgnoreCase) && ScenarioDifficultyPairs.Contains(PairIndex)))
			PairConfigs[PairIndex].bStableCover = true;
		if ((FParse::Param(FCommandLine::Get(), TEXT("DSimSharedQLearner")) || (bEditorDemoApplied &&
			(EditorDemoMode == EDSimEditorDemoMode::SharedQ || EditorDemoMode == EDSimEditorDemoMode::FrozenSharedQ))) && PairConfigs[PairIndex].bEnabled)
			PairConfigs[PairIndex].PolicyBackendClass = UDSimSynchronizedQPolicyBackend::StaticClass();
		if (PairLimit > 0 && PairIndex >= PairLimit)
		{
			PairConfigs[PairIndex].bEnabled = false;
		}
		if (OnlyPair != INDEX_NONE && PairIndex != OnlyPair)
			PairConfigs[PairIndex].bEnabled = false;
		if (EpisodeLimit > 0)
		{
			PairConfigs[PairIndex].EpisodesCount = FParse::Param(FCommandLine::Get(), TEXT("DSimExactEpisodeLimit"))
				? EpisodeLimit : FMath::Min(PairConfigs[PairIndex].EpisodesCount, EpisodeLimit);
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimSkipTrainingSave")))
		{
			PairConfigs[PairIndex].bSaveTrainingDataAfterEachEpisode = false;
		}
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimFreshTraining")))
		{
			PairConfigs[PairIndex].InitialTrainingFile.Empty();
			PairConfigs[PairIndex].bLoadInitialTrainingFileOnExperimentStart = false;
		}
		if (bEvaluationOnly && PairIndex == OnlyPair)
		{
			PairConfigs[PairIndex].InitialTrainingFile = EvaluationTable;
			PairConfigs[PairIndex].bLoadInitialTrainingFileOnExperimentStart = true;
			PairConfigs[PairIndex].bSaveTrainingDataAfterEachEpisode = false;
		}
	}
	bSharedQLearner = FParse::Param(FCommandLine::Get(), TEXT("DSimSharedQLearner")) || (bEditorDemoApplied &&
		(EditorDemoMode == EDSimEditorDemoMode::SharedQ || EditorDemoMode == EDSimEditorDemoMode::FrozenSharedQ));
	FString TacticalTDScriptedPolicy;
	const bool bTacticalTDHasScriptedPolicy = FParse::Value(FCommandLine::Get(), TEXT("DSimScriptedPolicy="), TacticalTDScriptedPolicy, false);
	if (DSimTacticalTabularEnabled() &&
		(bSharedQLearner || BenchmarkArenaCount != 1 || OnlyPair != 0 ||
		 PairConfigs[0].AlgorithmClass != (FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularSarsaV1")) ?
			 UDSimSarsaAlgorithmComponent::StaticClass() :
			 FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularDoubleQV1")) ?
			 UDSimDoubleQLearningAlgorithmComponent::StaticClass() :
			 FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularEpisodicV1")) ?
			 UDSimReinforcementLearningComp::StaticClass() : UDSimTDQLearningAlgorithmComponent::StaticClass()) ||
		 PairConfigs[0].ObservationVersion != 2 || PairConfigs[0].RewardSchemaVersion != 2 ||
		 !PairConfigs[0].bStableCover || !bSeedTrainingRng ||
		 bTacticalTDHasScriptedPolicy))
		UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Requires seeded one-pair TD, observation/reward v2 and stable cover"));
	if (bSharedQLearner)
	{
		if (bEditorDemoApplied)
		{
			SharedQStateVersion = EditorDemoQStateVersion;
			SharedQAlpha = EditorDemoAlpha;
			SharedQGamma = EditorDemoGamma;
			SharedQEpsilon = EditorDemoEpsilon;
		}
		FParse::Value(FCommandLine::Get(), TEXT("DSimSharedQStateVersion="), SharedQStateVersion);
		if (SharedQStateVersion != 1 && SharedQStateVersion != 2)
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid state representation version %d"), SharedQStateVersion);
		bSharedQScriptedControl = FParse::Param(FCommandLine::Get(), TEXT("DSimSharedQScriptedTowardGoal"));
		bSharedQEvaluationOnly = bEditorFrozen;
		if (bEditorFrozen) SharedQEvaluationCheckpoint = EditorDemoFrozenSharedQCheckpoint;
		else bSharedQEvaluationOnly = FParse::Value(FCommandLine::Get(), TEXT("DSimSharedQEvaluationCheckpoint="), SharedQEvaluationCheckpoint);
		if (bSharedQScriptedControl && bSharedQEvaluationOnly)
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Scripted control cannot be frozen-policy evaluation"));
		const bool bTransitions = FParse::Value(FCommandLine::Get(), TEXT("DSimSyncTransitions="), SharedQInterval);
		bSharedQEpisodeBarrier = !bTransitions && FParse::Value(FCommandLine::Get(), TEXT("DSimSyncEpisodes="), SharedQInterval);
		if (bEditorDemoApplied && !bTransitions && !bSharedQEpisodeBarrier)
		{
			SharedQInterval = EditorDemoSyncEpisodes;
			bSharedQEpisodeBarrier = true;
		}
		if (BenchmarkArenaCount < 1 || BenchmarkArenaCount > 4 || SharedQInterval < 1 ||
			(bTransitions && FParse::Param(FCommandLine::Get(), TEXT("DSimSyncEpisodes"))) ||
			(!bTransitions && !bSharedQEpisodeBarrier) || !bSeedTrainingRng ||
			(!bSharedQEvaluationOnly && !bEditorDemoApplied && !FParse::Param(FCommandLine::Get(), TEXT("DSimFreshTraining"))) ||
			(bSharedQEvaluationOnly && !FPaths::FileExists(SharedQEvaluationCheckpoint)) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimPythonPolicy")) ||
			!FixedActionBudgets.IsEmpty())
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Requires 1..4 physical pairs, one positive barrier interval, fresh seeded training and no external policy"));
		FParse::Value(FCommandLine::Get(), TEXT("DSimSharedQAlpha="), SharedQAlpha);
		FParse::Value(FCommandLine::Get(), TEXT("DSimSharedQGamma="), SharedQGamma);
		FParse::Value(FCommandLine::Get(), TEXT("DSimSharedQEpsilon="), SharedQEpsilon);
		if (!FMath::IsFinite(SharedQEpsilon) || SharedQEpsilon < 0.f || SharedQEpsilon > 1.f)
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid epsilon"));
		for (int32 PairIndex = 0; PairIndex < BenchmarkArenaCount; ++PairIndex)
			if (!PairConfigs[PairIndex].bEnabled || PairConfigs[PairIndex].ObservationVersion != 2 ||
				PairConfigs[PairIndex].RewardSchemaVersion != 2 || !PairConfigs[PairIndex].bStableCover)
				UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Pair %d must use observation v2, reward v2 and stable cover"), PairIndex);
		UE_LOG(LogTemp, Display, TEXT("[SharedQ] arenas=%d mode=%s interval=%d alpha=%.6f gamma=%.6f epsilon=%.6f"),
			BenchmarkArenaCount, bSharedQEpisodeBarrier ? TEXT("episodes") : TEXT("transitions"),
			SharedQInterval, SharedQAlpha, SharedQGamma, SharedQEpsilon);
	}

	FString BudgetList;
	FString ActionBudgetList;
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimFixedActionBudgets="), ActionBudgetList, false))
	{
		TArray<FString> Tokens; ActionBudgetList.ParseIntoArray(Tokens, TEXT(","), false);
		if (BenchmarkArenaCount < 1 || Tokens.Num() != BenchmarkArenaCount ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimAllPairsRL")) ||
			!FParse::Value(FCommandLine::Get(), TEXT("DSimScriptedPolicy="), BudgetList) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimPythonPolicy")))
			UE_LOG(LogTemp, Fatal, TEXT("[FixedWorkload] Requires physical benchmark pairs and scripted in-process policy"));
		for (int32 I=0; I<Tokens.Num(); ++I)
		{
			if (!Tokens[I].IsNumeric() || FCString::Atoi(*Tokens[I]) <= 0)
				UE_LOG(LogTemp, Fatal, TEXT("[FixedWorkload] Invalid action quota at pair %d"), I);
			FixedActionBudgets.Add(FCString::Atoi(*Tokens[I]));
			PairConfigs[I].EpisodesCount = 1000000; // Terminations reset until the exact executed-action quota is met.
		}
	}
	BudgetList.Empty();
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimEpisodeBudgets="), BudgetList, false))
	{
		if (!FixedActionBudgets.IsEmpty()) UE_LOG(LogTemp, Fatal, TEXT("[FixedWorkload] Episode and action budgets are mutually exclusive"));
		TArray<FString> Budgets; BudgetList.ParseIntoArray(Budgets, TEXT(","), false);
		if (BenchmarkArenaCount < 1 || Budgets.Num() != BenchmarkArenaCount)
			UE_LOG(LogTemp, Fatal, TEXT("[Benchmark] Episode budgets must match the requested physical arenas"));
		for (int32 I=0; I<Budgets.Num(); ++I)
		{
			if (!Budgets[I].IsNumeric() || FCString::Atoi(*Budgets[I]) <= 0)
				UE_LOG(LogTemp, Fatal, TEXT("[Benchmark] Episode budgets must be positive integers"));
			PairConfigs[I].EpisodesCount=FCString::Atoi(*Budgets[I]);
			UE_LOG(LogTemp, Display, TEXT("[BenchmarkBudget] pair=%d episodes=%d"), I, PairConfigs[I].EpisodesCount);
		}
	}
	FString SharedActionList;
	if (FParse::Value(FCommandLine::Get(), TEXT("DSimSharedQActionBudgets="), SharedActionList, false))
	{
		TArray<FString> Tokens;
		SharedActionList.ParseIntoArray(Tokens, TEXT(","), false);
		if (!bSharedQLearner || bSharedQEvaluationOnly || Tokens.Num() != BenchmarkArenaCount || !BudgetList.IsEmpty())
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid action-budget configuration"));
		for (int32 PairIndex=0; PairIndex<Tokens.Num(); ++PairIndex)
		{
			if (!Tokens[PairIndex].IsNumeric() || FCString::Atoi(*Tokens[PairIndex]) < 1)
				UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid action budget pair=%d"), PairIndex);
			if (FParse::Param(FCommandLine::Get(), TEXT("DSimHybridTacticalMediumPilot")) && FCString::Atoi(*Tokens[PairIndex]) > 120)
				UE_LOG(LogTemp, Fatal, TEXT("[HybridTacticalMedium] Action budget exceeds 120"));
			SharedQActionBudgets.Add(FCString::Atoi(*Tokens[PairIndex]));
			PairConfigs[PairIndex].EpisodesCount = 1000000;
		}
	}
	BuildRuntimes();
	SaveInitialSnapshots();

	if (bStartOnBeginPlay)
	{
		StartExperiment();
	}
}

void ADSimSimulationManager::Tick(float DeltaTime)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_Tick);
	Super::Tick(DeltaTime);
	if (RequestedFixedSimulationFPS > 0 && ExperimentState == EDSimExperimentState::Running)
	{
		++FixedWorldSteps;
		FixedSimulatedSeconds += DeltaTime;
		for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
			if (PairConfigs[PairIndex].bEnabled && PairRuntimes.IsValidIndex(PairIndex) && PairRuntimes[PairIndex].bEpisodeRunning)
			{
				++PairRuntimes[PairIndex].FixedActiveWorldSteps;
				PairRuntimes[PairIndex].FixedActiveSimulatedSeconds += DeltaTime;
			}
		FixedMinStepSeconds = FMath::Min(FixedMinStepSeconds, static_cast<double>(DeltaTime));
		FixedMaxStepSeconds = FMath::Max(FixedMaxStepSeconds, static_cast<double>(DeltaTime));
		if (RequestedFixedSimulationFPS > 0 && FMath::Abs(static_cast<double>(DeltaTime) - 1.0 / RequestedFixedSimulationFPS) > 0.0001)
			++FixedStepMismatchCount;
		if (bTraceFixedSteps)
		{
			for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
			{
				if (!PairConfigs[PairIndex].bEnabled || !PairRuntimes.IsValidIndex(PairIndex) || !PairRuntimes[PairIndex].bEpisodeRunning) continue;
				const auto& Pair = PairConfigs[PairIndex];
				const FVector BotPos = Pair.Bot ? Pair.Bot->GetActorLocation() : FVector::ZeroVector;
				const FVector BotVel = Pair.Bot ? Pair.Bot->GetVelocity() : FVector::ZeroVector;
				const FVector DronePos = Pair.Drone ? Pair.Drone->GetActorLocation() : FVector::ZeroVector;
				const FVector DroneVel = Pair.Drone ? Pair.Drone->GetVelocity() : FVector::ZeroVector;
				const FRotator DroneRot = Pair.Drone ? Pair.Drone->GetActorRotation() : FRotator::ZeroRotator;
				const int32 MovementMode = Pair.Bot && Pair.Bot->GetCharacterMovement() ? static_cast<int32>(Pair.Bot->GetCharacterMovement()->MovementMode) : -1;
				FString States;
				if (Pair.Drone)
					if (const UStateTreeComponent* Tree = Pair.Drone->FindComponentByClass<UStateTreeComponent>())
						for (const FName State : Tree->GetActiveStateNames()) { if (!States.IsEmpty()) States += TEXT("|"); States += State.ToString(); }
				FString BTNode;
				int32 Action = 0;
				if (Pair.Bot)
					if (const ADSimCharacterAIController* Controller = Cast<ADSimCharacterAIController>(Pair.Bot->GetController()))
					{
						if (const UBehaviorTreeComponent* BT = Cast<UBehaviorTreeComponent>(Controller->GetBrainComponent()))
							if (const UBTNode* Node = BT->GetActiveNode()) BTNode = Node->GetNodeName();
						if (const UBlackboardComponent* Blackboard = Controller->GetBlackboardComponent()) Action = Blackboard->GetValueAsEnum(AIBlackboardKeys::CurrentBotAction);
					}
				States.ReplaceInline(TEXT(","), TEXT(";")); BTNode.ReplaceInline(TEXT(","), TEXT(";"));
				FixedStepTraceRows += FString::Printf(TEXT("%lld,%d,%d,%.9f,%.9f,%.6f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%s,%s,%d\n"),
					FixedWorldSteps, PairIndex, PairRuntimes[PairIndex].CurrentEpisodeId, DeltaTime, FixedSimulatedSeconds, GetWorld()->GetTimeSeconds(),
					BotPos.X, BotPos.Y, BotPos.Z, BotVel.X, BotVel.Y, BotVel.Z, MovementMode,
					DronePos.X, DronePos.Y, DronePos.Z, DroneVel.X, DroneVel.Y, DroneVel.Z,
					DroneRot.Pitch, DroneRot.Yaw, DroneRot.Roll, *States, *BTNode, Action);
			}
		}
		for (int32 I=0; I<FixedActionBudgets.Num(); ++I)
		{
			if (!PairRuntimes.IsValidIndex(I) || !PairRuntimes[I].bEpisodeRunning) continue;
			FDSimExperimentPairRuntime& Runtime = PairRuntimes[I];
			if (Runtime.FixedObservedTransitions >= FixedActionBudgets[I])
			{
				UDSimBotAgentComponent* Agent = IsValid(PairConfigs[I].Bot)
					? PairConfigs[I].Bot->FindComponentByClass<UDSimBotAgentComponent>() : nullptr;
				if (!Agent || Agent->HasPendingAction() || Runtime.FixedObservedTransitions != FixedActionBudgets[I])
					UE_LOG(LogTemp, Fatal, TEXT("[FixedWorkload] Pair %d has rejected/overshot/pending action at quota"), I);
				PairConfigs[I].EpisodesCount = Runtime.CompletedEpisodes + 1;
				++FixedBoundaryResets;
				FinishEpisodeForPair(I, EDSimEpisodeFinishReason::StoppedManually);
			}
		}
	}
	if (bPerformanceMonitoringEnabled && ExperimentState == EDSimExperimentState::Running && FPlatformTime::Seconds() - LastPerformanceSampleAt >= 1.0)
		SampleProcessPerformance();

	if (bDrawDebugInfo)
	{
		DrawDebugInfo();
	}
}

void ADSimSimulationManager::StartExperiment()
{
	if (ExperimentState == EDSimExperimentState::Running)
	{
		return;
	}
	if (bEditorDemoApplied)
	{
		FString DemoCommandMode;
		if (!FParse::Value(FCommandLine::Get(), TEXT("DSimEditorDemoMode="), DemoCommandMode) &&
			IFileManager::Get().DirectoryExists(*BuildRunDirectory()))
		{
			UE_LOG(LogTemp, Error, TEXT("[EditorDemo] Run directory already exists; choose a fresh RunId: %s"), *BuildRunDirectory());
			return;
		}
		if (EditorDemoClock == EDSimEditorDemoClock::UncappedFixedStep && GetWorld()->WorldType == EWorldType::PIE)
		{
			UE_LOG(LogTemp, Error, TEXT("[EditorDemo] Uncapped fixed step is Standalone-only"));
			return;
		}
		ApplyEditorDemoClock();
	}

	FParse::Value(FCommandLine::Get(), TEXT("DSimCheckpointIdentity="), FullCheckpointIdentity);
	FParse::Value(FCommandLine::Get(), TEXT("DSimResumeCheckpoint="), ResumeCheckpointPath);
	if (!FullCheckpointIdentity.IsEmpty() || !ResumeCheckpointPath.IsEmpty())
	{
		int32 Enabled = 0;
		for (const auto& Pair : PairConfigs) if (Pair.bEnabled) ++Enabled;
		if (Enabled != 1 || FullCheckpointIdentity.IsEmpty() || !bSeedTrainingRng)
		{
			UE_LOG(LogTemp, Fatal, TEXT("[Checkpoint] Requires one pair, identity and seeded training RNG"));
			return;
		}
	}
	BuildRuntimes();
	if (!bHasStartedExperiment) SaveInitialSnapshots();
	if (BenchmarkArenaCount > 0) ValidateBenchmarkArenas();
	bHasStartedExperiment = true;

	ExperimentState = EDSimExperimentState::Running;
	RunWallStartedAt = FPlatformTime::Seconds();
	LastPerformanceSampleAt = RunWallStartedAt;
#if PLATFORM_WINDOWS
	LastProcessCpuSeconds = DSimProcessCpuSeconds();
#endif
	WrittenEpisodeKeys.Reset();
	FixedWorldSteps = 0;
	FixedSimulatedSeconds = 0.0;
	FixedMinStepSeconds = TNumericLimits<double>::Max();
	FixedMaxStepSeconds = 0.0;
	FixedStepMismatchCount = 0;
	bTraceFixedSteps = FParse::Param(FCommandLine::Get(), TEXT("DSimTraceFixedSteps"));
	bQuantizeFixedTimers = FParse::Param(FCommandLine::Get(), TEXT("DSimQuantizeFixedTimers"));
	FixedStepTraceRows = TEXT("world_step,pair_index,episode_id,delta_seconds,run_sim_seconds,world_seconds,bot_x,bot_y,bot_z,bot_vx,bot_vy,bot_vz,bot_movement_mode,drone_x,drone_y,drone_z,drone_vx,drone_vy,drone_vz,drone_pitch,drone_yaw,drone_roll,drone_states,bt_node,current_action\n");
	FixedTransitionTraceRows = TEXT("world_step,pair_index,episode_id,step_index,action,reward,terminated,truncated,cover_reached,observation\n");
	FixedEventTraceRows = TEXT("world_step,pair_index,episode_id,event,actor,other_actor,component,blocking_hit,impact_x,impact_y,impact_z\n");
	RequestedFixedSimulationFPS = 0;
	FParse::Value(FCommandLine::Get(), TEXT("DSimFixedSimulationFPS="), RequestedFixedSimulationFPS);
	int32 PacedFPS = 0;
	bFixedClockPaced = FParse::Value(FCommandLine::Get(), TEXT("DSimFixedPacedFPS="), PacedFPS);
	if (bEditorDemoApplied && EditorDemoClock != EDSimEditorDemoClock::Ordinary)
	{
		RequestedFixedSimulationFPS = EditorDemoFixedFPS;
		bFixedClockPaced = EditorDemoClock == EDSimEditorDemoClock::PacedFixedStep;
		PacedFPS = bFixedClockPaced ? EditorDemoFixedFPS : 0;
	}
	const bool bFixedTimeoutProbe = FParse::Param(FCommandLine::Get(), TEXT("DSimFixedTimeoutProbe"));
	const bool bFixedTrainingPilot = FParse::Param(FCommandLine::Get(), TEXT("DSimFixedTrainingPilot"));
	const bool bTacticalGoalPilot = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalGoalV2")) &&
		FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousExposedRouteProbe")) &&
		FParse::Param(FCommandLine::Get(), TEXT("DSimReachableLocalGoalV2")) &&
		FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")) &&
		BenchmarkArenaCount == 1 && RequestedFixedSimulationFPS == 60 && !bSharedQLearner;
	const bool bHybridGoalOnlyPilot = FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyPilot"));
	const bool bHybridGoalOnlyTwoArenaPilot = FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyTwoArenaPilot"));
	const bool bHybridGoalOnlyFourArenaPilot = FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyFourArenaPilot"));
	const bool bHybridTacticalMediumPilot = FParse::Param(FCommandLine::Get(), TEXT("DSimHybridTacticalMediumPilot"));
	if (DSimTacticalTabularEnabled() &&
		(!bTacticalGoalPilot || !bFixedClockPaced || PacedFPS != 60 ||
		 !FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2")) ||
		 !FParse::Param(FCommandLine::Get(), TEXT("DSimDeterministicBTService")) ||
		 !bQuantizeFixedTimers || !FParse::Param(FCommandLine::Get(), TEXT("DSimQuantizeNavBlockDetection")) ||
		 !FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalCoverPointV2")) ||
		 !FParse::Param(FCommandLine::Get(), TEXT("DSimExactEpisodeLimit"))))
		UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Requires fixed paced 60 Hz Tactical Medium V2 controls"));
	const bool bTacticalHybridMediumV1 = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalHybridMediumV1"));
	const bool bTacticalHybrid30Pilot = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalHybridMedium30Pilot"));
	const bool bThesisOvernight300 = FParse::Param(FCommandLine::Get(), TEXT("DSimThesisOvernight300"));
	const bool bFinalInsightsEight = FParse::Param(FCommandLine::Get(), TEXT("DSimFinalInsightsEight"));
	if (bFinalInsightsEight && (!bTacticalHybridMediumV1 || !bHybridTacticalMediumPilot || !bSharedQLearner ||
		bSharedQEvaluationOnly || bTacticalHybrid30Pilot || bThesisOvernight300 || !bFixedClockPaced ||
		(BenchmarkArenaCount != 1 && BenchmarkArenaCount != 2 && BenchmarkArenaCount != 4)))
		UE_LOG(LogTemp, Fatal, TEXT("[FinalInsightsEight] Requires guarded paced 1/2/4-arena shared-Q Tactical Hybrid V1"));
	const bool bHybridGoalOnly = bHybridGoalOnlyPilot || bHybridGoalOnlyTwoArenaPilot || bHybridGoalOnlyFourArenaPilot;
	const bool bHybridPilot = bHybridGoalOnly || bHybridTacticalMediumPilot;
	if (bHybridGoalOnly && (static_cast<int32>(bHybridGoalOnlyPilot) + static_cast<int32>(bHybridGoalOnlyTwoArenaPilot) +
		static_cast<int32>(bHybridGoalOnlyFourArenaPilot) != 1 ||
		!bSharedQLearner || bSharedQEvaluationOnly || bSharedQScriptedControl ||
		!bSharedQEpisodeBarrier || SharedQInterval != 1 ||
		BenchmarkArenaCount != (bHybridGoalOnlyFourArenaPilot ? 4 : bHybridGoalOnlyTwoArenaPilot ? 2 : 1) || RequestedFixedSimulationFPS != 60 ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimGoalOnlyValidation")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimDeterministicBTService")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimQuantizeNavBlockDetection")) ||
		!bQuantizeFixedTimers || !bTraceFixedSteps || !FixedActionBudgets.IsEmpty() ||
		!SharedQActionBudgets.IsEmpty() || bFixedTimeoutProbe || bFixedTrainingPilot))
		UE_LOG(LogTemp, Fatal, TEXT("[HybridPilot] Requires exactly one, two or four GoalOnly fixed-60-Hz shared-Q training arenas with one-episode barrier and deterministic timing controls"));
	FString TacticalCheckpointTargets;
	const bool bTacticalCheckpointProtocol = FParse::Value(FCommandLine::Get(), TEXT("DSimSharedQEpisodeCheckpointTargets="), TacticalCheckpointTargets, false);
	FString TacticalEpisodeCheckpoints;
	const bool bTacticalEpisodeProtocol = FParse::Value(FCommandLine::Get(), TEXT("DSimSharedQEpisodeCheckpoints="), TacticalEpisodeCheckpoints, false);
	FString TacticalDifficulty, TacticalDifficultyPairs;
	float TacticalGoalDistance = 0.f, TacticalLateralOffset = 0.f, TacticalBotSpeed = 0.f;
	const auto HasFrozenTacticalValue = [](const TCHAR* Key, float Expected)
	{
		float Actual = 0.f;
		return FParse::Value(FCommandLine::Get(), Key, Actual) && FMath::IsNearlyEqual(Actual, Expected);
	};
	if (bHybridTacticalMediumPilot && !bTacticalHybridMediumV1 && (bHybridGoalOnly || !bSharedQLearner || bSharedQScriptedControl ||
		!bSharedQEpisodeBarrier || SharedQInterval != 1 || BenchmarkArenaCount != 1 || RequestedFixedSimulationFPS != 60 ||
		!PairConfigs.IsValidIndex(0) || !PairConfigs[0].bEnabled ||
		!FMath::IsNearlyEqual(PairConfigs[0].EpisodeTimeoutSeconds, 65.f) ||
		!FParse::Value(FCommandLine::Get(), TEXT("DSimDifficulty="), TacticalDifficulty) || TacticalDifficulty != TEXT("Medium") ||
		!FParse::Value(FCommandLine::Get(), TEXT("DSimDifficultyPairs="), TacticalDifficultyPairs) || TacticalDifficultyPairs != TEXT("0") ||
		(bSharedQEvaluationOnly ? (bTacticalCheckpointProtocol || bTacticalEpisodeProtocol ||
			!SharedQActionBudgets.IsEmpty() || PairConfigs[0].EpisodesCount < 1 || PairConfigs[0].EpisodesCount > 5 ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimExactEpisodeLimit"))) :
			bTacticalEpisodeProtocol ? (!(TacticalEpisodeCheckpoints == TEXT("2,5") && PairConfigs[0].EpisodesCount == 5 ||
				TacticalEpisodeCheckpoints == TEXT("10,30") && PairConfigs[0].EpisodesCount == 30 ||
				bThesisOvernight300 && BenchmarkArenaCount == 1 &&
				((TacticalEpisodeCheckpoints == TEXT("2") && PairConfigs[0].EpisodesCount == 2) ||
				 (TacticalEpisodeCheckpoints == TEXT("10,25,50,100,150,200,250,300") && PairConfigs[0].EpisodesCount == 300))) || bTacticalCheckpointProtocol ||
				!SharedQActionBudgets.IsEmpty() ||
				!FParse::Param(FCommandLine::Get(), TEXT("DSimExactEpisodeLimit"))) :
			bTacticalCheckpointProtocol ? (TacticalCheckpointTargets != TEXT("60,120") ||
				!SharedQActionBudgets.IsEmpty() || PairConfigs[0].EpisodesCount < 4 || PairConfigs[0].EpisodesCount > 5) :
				SharedQActionBudgets.Num() != 1) ||
		!FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalGoalDistanceCm="), TacticalGoalDistance) ||
		!FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalLateralOffsetCm="), TacticalLateralOffset) ||
		!FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalBotSpeedCmS="), TacticalBotSpeed) ||
		!FMath::IsNearlyEqual(TacticalGoalDistance, 3000.f) || !FMath::IsNearlyEqual(TacticalLateralOffset, 600.f) ||
		!FMath::IsNearlyEqual(TacticalBotSpeed, -1.f) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousHornbeamProbe")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimDroneLocalAvoidanceProbe")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousCoverAttackProbe")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousExposedRouteProbe")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalGoalV2")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimReachableLocalGoalV2")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalCoverPointV2")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2")) ||
		!HasFrozenTacticalValue(TEXT("DSimAttackV2Horizon="), 1.5f) ||
		!HasFrozenTacticalValue(TEXT("DSimAttackV2Correction="), 0.1f) ||
		!HasFrozenTacticalValue(TEXT("DSimAttackV2TurnRate="), 180.f) ||
		!HasFrozenTacticalValue(TEXT("DSimAttackV2Duration="), 3.f) ||
		!HasFrozenTacticalValue(TEXT("DSimAttackV2AimOffsetZ="), -32.f) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimDeterministicBTService")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimQuantizeNavBlockDetection")) ||
		!bQuantizeFixedTimers || !bTraceFixedSteps || !FixedActionBudgets.IsEmpty() ||
		bFixedTimeoutProbe || bFixedTrainingPilot))
		UE_LOG(LogTemp, Fatal, TEXT("[HybridTacticalMedium] Requires the frozen one-arena Tactical Medium V2 fixed-60-Hz shared-Q profile"));
	if (bTacticalHybridMediumV1)
	{
		if (bTacticalHybrid30Pilot || bThesisOvernight300 || bFinalInsightsEight)
		{
			const TArray<int32> Expected = bFinalInsightsEight ? (BenchmarkArenaCount == 1 ? TArray<int32>{8} :
				BenchmarkArenaCount == 2 ? TArray<int32>{4, 4} : TArray<int32>{2, 2, 2, 2}) :
				bThesisOvernight300 ? TArray<int32>{75, 75, 75, 75} : BenchmarkArenaCount == 1 ? TArray<int32>{30} :
				BenchmarkArenaCount == 2 ? TArray<int32>{15, 15} : TArray<int32>{8, 8, 7, 7};
			if (bThesisOvernight300 ? BenchmarkArenaCount != 4 : BenchmarkArenaCount != 1 && BenchmarkArenaCount != 2 && BenchmarkArenaCount != 4)
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalHybridV1] invalid 30-episode arena count"));
			for (int32 PairIndex = 0; PairIndex < BenchmarkArenaCount; ++PairIndex)
				if (PairConfigs[PairIndex].EpisodesCount != Expected[PairIndex])
					UE_LOG(LogTemp, Fatal, TEXT("[TacticalHybridV1] invalid 30-episode budget pair=%d"), PairIndex);
		}
		FString ScriptedPolicy, CoverNames;
		const bool bHasScriptedPolicy = FParse::Value(FCommandLine::Get(), TEXT("DSimScriptedPolicy="), ScriptedPolicy, false);
		if ((BenchmarkArenaCount != 1 && BenchmarkArenaCount != 2 && BenchmarkArenaCount != 4) ||
			!bParallelSeedInterleave ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousHornbeamProbe")) ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")) ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousCoverAttackProbe")) ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousExposedRouteProbe")) ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalGoalV2")) ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalCoverPointV2")) ||
			!FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2")) ||
			!HasFrozenTacticalValue(TEXT("DSimTacticalGoalDistanceCm="), 3000.f) ||
			!HasFrozenTacticalValue(TEXT("DSimTacticalLateralOffsetCm="), 600.f) ||
			!HasFrozenTacticalValue(TEXT("DSimTacticalBotSpeedCmS="), -1.f) ||
			!HasFrozenTacticalValue(TEXT("DSimAttackV2Horizon="), 1.5f) ||
			!HasFrozenTacticalValue(TEXT("DSimAttackV2Correction="), 0.1f) ||
			!HasFrozenTacticalValue(TEXT("DSimAttackV2TurnRate="), 180.f) ||
			!HasFrozenTacticalValue(TEXT("DSimAttackV2Duration="), 3.f) ||
			!HasFrozenTacticalValue(TEXT("DSimAttackV2AimOffsetZ="), -32.f) ||
			!FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalHybridCoverNames="), CoverNames, false) ||
			CoverNames != TEXT("BP_Cover_C_0,BP_Cover_C_177,BP_Cover_C_213,BP_Cover_C_259") ||
			(bSharedQLearner ? (!bHybridTacticalMediumPilot || bHasScriptedPolicy || bHybridGoalOnly ||
				!bSharedQEpisodeBarrier || SharedQInterval != 1 || RequestedFixedSimulationFPS != 60 ||
				(!bSharedQEvaluationOnly && !bTacticalEpisodeProtocol) ||
				!(bSharedQEvaluationOnly ? (BenchmarkArenaCount == 1 && PairConfigs[0].EpisodesCount == 1 &&
					!bTacticalEpisodeProtocol && !bTacticalHybrid30Pilot && !bThesisOvernight300) : bThesisOvernight300 ?
				(BenchmarkArenaCount == 4 && TacticalEpisodeCheckpoints == TEXT("3,7,13,25,38,50,63,75")) : bFinalInsightsEight ?
				((BenchmarkArenaCount == 1 && TacticalEpisodeCheckpoints == TEXT("8")) ||
				 (BenchmarkArenaCount == 2 && TacticalEpisodeCheckpoints == TEXT("4")) ||
				 (BenchmarkArenaCount == 4 && TacticalEpisodeCheckpoints == TEXT("2"))) : bTacticalHybrid30Pilot ?
					((BenchmarkArenaCount == 1 && TacticalEpisodeCheckpoints == TEXT("30")) ||
					 (BenchmarkArenaCount == 2 && TacticalEpisodeCheckpoints == TEXT("15")) ||
					 (BenchmarkArenaCount == 4 && TacticalEpisodeCheckpoints == TEXT("8"))) :
					((TacticalEpisodeCheckpoints == TEXT("1") && PairConfigs[0].EpisodesCount == 1) ||
					 (TacticalEpisodeCheckpoints == TEXT("1,2") && PairConfigs[0].EpisodesCount == 2))) ||
				bTacticalCheckpointProtocol || !SharedQActionBudgets.IsEmpty() ||
				!FParse::Param(FCommandLine::Get(), TEXT("DSimExactEpisodeLimit")) ||
				!bTraceFixedSteps || !bQuantizeFixedTimers ||
				!FParse::Param(FCommandLine::Get(), TEXT("DSimDeterministicBTService")) ||
				!FParse::Param(FCommandLine::Get(), TEXT("DSimQuantizeNavBlockDetection"))) :
				(!bHasScriptedPolicy || bHybridTacticalMediumPilot)))
			UE_LOG(LogTemp, Fatal, TEXT("[TacticalHybridV1] invalid guarded scenario profile"));
		for (int32 PairIndex = 0; PairIndex < BenchmarkArenaCount; ++PairIndex)
		{
			const auto& Pair = PairConfigs[PairIndex];
			if (!Pair.bEnabled || !IsValid(Pair.Bot) || !IsValid(Pair.Drone) ||
				!FMath::IsNearlyEqual(Pair.EpisodeTimeoutSeconds, 65.f) || Pair.RewardSchemaVersion != 2 ||
				Pair.ObservationVersion != 2 || !Pair.bStableCover ||
				(bSharedQLearner && !bTacticalHybrid30Pilot && !bThesisOvernight300 && !bFinalInsightsEight && Pair.EpisodesCount != PairConfigs[0].EpisodesCount))
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalHybridV1] pair %d failed configuration gate"), PairIndex);
		}
	}
	if (bFixedTimeoutProbe && (RequestedFixedSimulationFPS <= 0 || !FixedActionBudgets.IsEmpty() ||
		BenchmarkArenaCount != 1 || !FParse::Param(FCommandLine::Get(), TEXT("DSimGoalOnlyValidation"))))
		UE_LOG(LogTemp, Fatal, TEXT("[FixedClock] Timeout probe requires one GoalOnly fixed-clock arena and no action quota"));
	if (bFixedTrainingPilot && (RequestedFixedSimulationFPS <= 0 || !FixedActionBudgets.IsEmpty() ||
		BenchmarkArenaCount != 0 || PairConfigs.Num() < 1 || !PairConfigs[0].bEnabled ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimGoalOnlyValidation"))))
		UE_LOG(LogTemp, Fatal, TEXT("[FixedClock] Training pilot requires one existing GoalOnly pair and no action quota"));
	if (RequestedFixedSimulationFPS > 0 && ((FixedActionBudgets.IsEmpty() && !bFixedTimeoutProbe && !bFixedTrainingPilot && !bHybridPilot && !bTacticalGoalPilot && !bEditorDemoApplied) ||
		(bFixedClockPaced ? (!GEngine || !GEngine->bUseFixedFrameRate || PacedFPS != RequestedFixedSimulationFPS)
			: !FApp::UseFixedTimeStep())))
		UE_LOG(LogTemp, Fatal, TEXT("[FixedClock] Invalid fixed clock or action budget configuration"));
	if (bQuantizeFixedTimers && RequestedFixedSimulationFPS <= 0)
		UE_LOG(LogTemp, Fatal, TEXT("[FixedClock] Quantized timers require fixed clock mode"));
	FixedBoundaryResets = 0;
	ValidatedSummaryHeaders.Reset();
	PerformanceSampleCount = 0;
	PerformanceSamplingWallSeconds = 0.0;
	PerformanceErrorCount = 0;
	CpuPercentSum = RamMBSum = PeakCpuPercent = PeakRamMB = 0.0;
	if (bSharedQLearner)
	{
		TArray<int32> ActivePairs;
		SharedQStreams.Reset();
		for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
			if (PairConfigs[PairIndex].bEnabled)
			{
				ActivePairs.Add(PairIndex);
				FRandomStream& Stream = SharedQStreams.Add(PairIndex);
				Stream.Initialize((bScenarioSeedOverride ? ScenarioSeedBase : PairConfigs[PairIndex].RandomSeed) ^ (0x4D595DF4 + PairIndex * 131));
			}
		const bool bConfigured = bSharedQEpisodeBarrier
			? SharedQ.ConfigureEpisodes(ActivePairs, SharedQInterval, SharedQAlpha, SharedQGamma)
			: SharedQ.Configure(ActivePairs, SharedQInterval, SharedQAlpha, SharedQGamma);
		if (!bConfigured) UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid central learner configuration"));
		SharedQInitialHash = TEXT("DA39A3EE5E6B4B0D3255BFEF95601890AFD80709");
		if (bSharedQEvaluationOnly && !LoadSharedQCheckpoint(SharedQEvaluationCheckpoint))
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Cannot load frozen Q checkpoint: %s"), *SharedQEvaluationCheckpoint);
		SharedQFinalHash = SharedQInitialHash;
		SharedBarrierRows = TEXT("PolicyVersion,AppliedTransitions,BarrierWallSeconds,PairIndex,PairExecutedActions,PairCompletedEpisodes,PairWaitingWallSeconds\n");
		SharedBarrierPhaseRows = TEXT("PolicyVersion,AppliedTransitions,CoreUpdateSeconds,CommitLifecycleLogSeconds,CheckpointWriteSeconds,PolicyDistributionAndSchedulingSeconds,TotalBarrierSeconds\n");
		SharedTransitionRows = TEXT("PairIndex,EpisodeId,StepIndex,PolicyVersion,State,Action,Reward,NextState,Terminal,WorldSeconds,StartGoalDx,StartGoalDy,NextGoalDx,NextGoalDy\n");
		SharedRewardRows = TEXT("PairIndex,EpisodeId,AgentUnassignedReward,AttributedToLastTransition,RemainingUnattributedReward\n");
		SharedActionLifecycleRows = TEXT("PairIndex,EpisodeId,StepIndex,Stage,PolicyVersion,WorldSeconds\n");
		SharedQUnattributedRewardTotal = 0.0;
		if (!bSharedQEvaluationOnly && !WriteSharedQCheckpoint())
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Cannot save initial policy checkpoint"));
	}
	TSet<FString> OutputDirectories;
	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (!PairConfigs[PairIndex].bEnabled) continue;
		if (bTraceFixedSteps)
		{
			if (IsValid(PairConfigs[PairIndex].Bot)) PairConfigs[PairIndex].Bot->OnActorHit.AddUniqueDynamic(this, &ADSimSimulationManager::HandleTraceActorHit);
			if (IsValid(PairConfigs[PairIndex].Drone)) PairConfigs[PairIndex].Drone->OnActorHit.AddUniqueDynamic(this, &ADSimSimulationManager::HandleTraceActorHit);
		}
		const FString Directory = BuildPairDirectory(PairConfigs[PairIndex]);
		if (OutputDirectories.Contains(Directory))
			RecordPerformanceError(PairIndex, TEXT("OutputPathCollision"), Directory);
		OutputDirectories.Add(Directory);
	}

	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (!PairConfigs[PairIndex].bEnabled)
		{
			if (PairRuntimes.IsValidIndex(PairIndex))
			{
				PairRuntimes[PairIndex].bPairFinished = true;
			}
			continue;
		}

		if (!PairConfigs[PairIndex].PolicyBackendClass)
		{
			EnsureAlgorithmForPair(PairIndex);
			ConfigureAlgorithmForPair(PairIndex);
			int32 TacticalStateVersion = 1;
			FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalStateEncodingVersion="), TacticalStateVersion);
			if (DSimTacticalTabularEnabled() &&
				!(FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularSarsaV1")) ?
					CastChecked<UDSimSarsaAlgorithmComponent>(PairRuntimes[PairIndex].ActiveAlgorithm)->SetTacticalStateEncodingVersion(TacticalStateVersion) :
					FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularDoubleQV1")) ?
					CastChecked<UDSimDoubleQLearningAlgorithmComponent>(PairRuntimes[PairIndex].ActiveAlgorithm)->SetTacticalStateEncodingVersion(TacticalStateVersion) :
					FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularEpisodicV1")) ?
					CastChecked<UDSimReinforcementLearningComp>(PairRuntimes[PairIndex].ActiveAlgorithm)->SetTacticalStateEncodingVersion(TacticalStateVersion) :
					CastChecked<UDSimTDQLearningAlgorithmComponent>(PairRuntimes[PairIndex].ActiveAlgorithm)->SetTacticalStateEncodingVersion(TacticalStateVersion)))
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Incompatible initial/evaluation state-encoding table"));
			if (DSimTacticalTabularEnabled() &&
				!FParse::Param(FCommandLine::Get(), TEXT("DSimEvaluationOnly")) &&
				ResumeCheckpointPath.IsEmpty() && !FullCheckpointIdentity.IsEmpty() &&
				!PairRuntimes[PairIndex].ActiveAlgorithm->SaveTrainingData(
					BuildPairDirectory(PairConfigs[PairIndex]) / TEXT("initial_table_ep_000.json")))
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalTDV1] Initial table snapshot failed"));
			if (!ResumeCheckpointPath.IsEmpty() && !PairRuntimes[PairIndex].ActiveAlgorithm->LoadFullCheckpoint(
				ResumeCheckpointPath, FullCheckpointIdentity, ResumeEpisodeOffset))
			{
				UE_LOG(LogTemp, Fatal, TEXT("[Checkpoint] Restore rejected: %s"), *ResumeCheckpointPath);
				return;
			}
			if (!ResumeCheckpointPath.IsEmpty())
			{
				if (!PairRuntimes[PairIndex].ActiveAlgorithm->SaveFullCheckpoint(
					BuildPairDirectory(PairConfigs[PairIndex]) / TEXT("restored_checkpoint.json"), FullCheckpointIdentity))
					UE_LOG(LogTemp, Fatal, TEXT("[Checkpoint] Cannot save restored-state verification"));
				UE_LOG(LogTemp, Display, TEXT("[Checkpoint] Restored last_episode=%d; next=%d"), ResumeEpisodeOffset, ResumeEpisodeOffset + 1);
			}
		}
		StartEpisodeForPair(PairIndex);
	}
}

void ADSimSimulationManager::StopExperiment()
{
	if (bStoppingExperiment) return;
	bStoppingExperiment = true;
	for (int32 PairIndex = 0; PairIndex < PairRuntimes.Num(); ++PairIndex)
	{
		FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
		if (Runtime.bEpisodeRunning)
		{
			FinishEpisodeForPair(PairIndex, EDSimEpisodeFinishReason::StoppedManually);
		}
		GetWorldTimerManager().ClearTimer(Runtime.TimeoutTimerHandle);
		GetWorldTimerManager().ClearTimer(Runtime.NextEpisodeTimerHandle);
		Runtime.bEpisodeRunning = false;
		Runtime.bPairFinished = true;
	}

	ExperimentState = EDSimExperimentState::Finished;
	if (bTraceFixedSteps)
	{
		for (const auto& Pair : PairConfigs)
		{
			if (IsValid(Pair.Bot)) Pair.Bot->OnActorHit.RemoveDynamic(this, &ADSimSimulationManager::HandleTraceActorHit);
			if (IsValid(Pair.Drone)) Pair.Drone->OnActorHit.RemoveDynamic(this, &ADSimSimulationManager::HandleTraceActorHit);
		}
		IFileManager::Get().MakeDirectory(*BuildRunDirectory(), true);
		if (!FFileHelper::SaveStringToFile(FixedStepTraceRows, *(BuildRunDirectory() / TEXT("step_trace.csv"))) ||
			!FFileHelper::SaveStringToFile(FixedTransitionTraceRows, *(BuildRunDirectory() / TEXT("transition_trace.csv"))) ||
			!FFileHelper::SaveStringToFile(FixedEventTraceRows, *(BuildRunDirectory() / TEXT("event_trace.csv"))))
			RecordPerformanceError(INDEX_NONE, TEXT("FixedClockTraceWrite"), BuildRunDirectory());
	}
	if (bSharedQLearner)
	{
		if (SharedQ.CanSynchronize()) SynchronizeSharedPolicy();
		IFileManager::Get().MakeDirectory(*BuildRunDirectory(), true);
		if (!FFileHelper::SaveStringToFile(SharedBarrierRows, *(BuildRunDirectory() / TEXT("shared_q_barriers.csv"))) ||
			!FFileHelper::SaveStringToFile(SharedBarrierPhaseRows, *(BuildRunDirectory() / TEXT("shared_q_barrier_phases.csv"))) ||
			!FFileHelper::SaveStringToFile(SharedTransitionRows, *(BuildRunDirectory() / TEXT("shared_q_transitions.csv"))) ||
			!FFileHelper::SaveStringToFile(SharedRewardRows, *(BuildRunDirectory() / TEXT("shared_q_rewards.csv"))) ||
			!FFileHelper::SaveStringToFile(SharedActionLifecycleRows, *(BuildRunDirectory() / TEXT("shared_q_action_lifecycle.csv"))))
			RecordPerformanceError(INDEX_NONE, TEXT("SharedQTelemetryWrite"), BuildRunDirectory());
	}
	if (bPerformanceMonitoringEnabled) SampleProcessPerformance();
	// The external runner stops the UE process as soon as the complete summary
	// appears. Flush opt-in decision evidence before it observes that summary.
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalDecisionTrace")) && GLog)
	{
		GLog->FlushThreadedLogs();
		GLog->Flush();
	}
	WriteRunSummary();
	RestoreEditorDemoClock();
	bStoppingExperiment = false;
}

void ADSimSimulationManager::HandleTraceActorHit(AActor* SelfActor, AActor* OtherActor, FVector NormalImpulse, const FHitResult& Hit)
{
	(void)NormalImpulse;
	if (!bTraceFixedSteps || ExperimentState != EDSimExperimentState::Running) return;
	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (PairConfigs[PairIndex].Bot != SelfActor && PairConfigs[PairIndex].Drone != SelfActor) continue;
		const int32 EpisodeId = PairRuntimes.IsValidIndex(PairIndex) ? PairRuntimes[PairIndex].CurrentEpisodeId : 0;
		FString Actor = SelfActor ? SelfActor->GetName() : TEXT("");
		FString Other = OtherActor ? OtherActor->GetName() : TEXT("");
		FString Component = Hit.GetComponent() ? Hit.GetComponent()->GetName() : TEXT("");
		Actor.ReplaceInline(TEXT(","), TEXT(";")); Other.ReplaceInline(TEXT(","), TEXT(";")); Component.ReplaceInline(TEXT(","), TEXT(";"));
		FixedEventTraceRows += FString::Printf(TEXT("%lld,%d,%d,collision,%s,%s,%s,%d,%.3f,%.3f,%.3f\n"),
			FixedWorldSteps, PairIndex, EpisodeId, *Actor, *Other, *Component, Hit.bBlockingHit ? 1 : 0,
			Hit.ImpactPoint.X, Hit.ImpactPoint.Y, Hit.ImpactPoint.Z);
		break;
	}
}

void ADSimSimulationManager::StartEpisodeForPair(int32 PairIndex)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_StartEpisodeForPair);
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex))
	{
		return;
	}

	FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];

	if (!Config.bEnabled || Runtime.bPairFinished)
	{
		return;
	}

	if (Runtime.CompletedEpisodes >= Config.EpisodesCount)
	{
		Runtime.bPairFinished = true;

		if (AreAllPairsFinished())
		{
			StopExperiment();
		}

		return;
	}

	Runtime.CurrentEpisodeId = ResumeEpisodeOffset + Runtime.CompletedEpisodes + 1;
	if (bTraceFixedSteps)
		FixedEventTraceRows += FString::Printf(TEXT("%lld,%d,%d,start,,,,0,0,0,0\n"), FixedWorldSteps, PairIndex, Runtime.CurrentEpisodeId);
	Runtime.EpisodeScenarioSeed = PairConfigs[PairIndex].RandomSeed;
	if (bUseScenarioSeed)
	{
		const int32 BaseSeed = bScenarioSeedOverride ? ScenarioSeedBase : PairConfigs[PairIndex].RandomSeed;
		int32 SeedOrdinal = PairIndex;
		int32 SeedStride = 1;
		if (bParallelSeedInterleave)
		{
			if (IndependentReferenceArenaCount == 4)
			{
				SeedOrdinal = PairIndex;
				SeedStride = 4;
			}
			else
			{
				SeedOrdinal = 0;
				SeedStride = 0;
				for (int32 Index = 0; Index < PairConfigs.Num(); ++Index)
					if (PairConfigs[Index].bEnabled)
					{
						if (Index < PairIndex) ++SeedOrdinal;
						++SeedStride;
					}
			}
		}
		Runtime.EpisodeScenarioSeed = BaseSeed + ((Runtime.CurrentEpisodeId - 1) * SeedStride + SeedOrdinal) * 7919;
		Runtime.ScenarioStream.Initialize(Runtime.EpisodeScenarioSeed);
		UE_LOG(LogTemp, Display, TEXT("[ScenarioSeed] run=%d pair=%d episode=%d seed=%d"),
			RunId, PairIndex, Runtime.CurrentEpisodeId, Runtime.EpisodeScenarioSeed);
	}
	Runtime.bEpisodeRunning = true;
	Runtime.EpisodeStartedAt = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0f;
	Runtime.EpisodeWallStartedAt = FPlatformTime::Seconds();
	Runtime.EpisodeErrorCount = 0;
	Runtime.bEpisodeSaveSucceeded = true;
	Runtime.SharedQAttributedTerminalReward = 0.0;
	Runtime.PausedWorldSeconds = 0.0f;
	Runtime.TimeoutInitialFrameAdjustment = 0.0f;
	Runtime.PPOActiveTimerSecondsAtFinish = 0.0;
	Runtime.GymTimingLedgerRows = TEXT("event,run_id,pair_index,episode_id,frame,world_seconds,timer_elapsed_seconds,timer_remaining_seconds,paused_world_seconds,active_world_seconds,bot_x,bot_y,bot_z,bot_vx,bot_vy,bot_vz,drone_x,drone_y,drone_z,drone_vx,drone_vy,drone_vz\n");
	Runtime.bDecisionPaused = false;
	Runtime.LastEpisodeResult = FDSimEpisodeResult();

	// РќР° РІСЃСЏРєРёР№ РІРёРїР°РґРѕРє Р·СѓРїРёРЅСЏС”РјРѕ РїРѕРїРµСЂРµРґРЅСЋ Р»РѕРіС–РєСѓ РїРµСЂРµРґ reset.
	StopPairLogic(PairIndex);

	ResetActorFromSnapshot(Runtime.DroneSnapshot);
	ResetActorFromSnapshot(Runtime.BotSnapshot);
	ResetActorFromSnapshot(Runtime.GoalSnapshot);
	ApplyScenarioDifficulty(PairIndex);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousHornbeamProbe")))
	{
		const bool bHybridMediumV1 = FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalHybridMediumV1"));
		if ((!bHybridMediumV1 && PairIndex != 0) || !FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")) ||
			!IsValid(Config.Drone) || !IsValid(Config.Bot))
			UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] invalid pair or physical collision"));
		FString CoverName = TEXT("BP_Cover_C_0");
		if (bHybridMediumV1)
		{
			FString CoverList;
			TArray<FString> Names;
			if (!FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalHybridCoverNames="), CoverList, false))
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalHybridV1] missing per-pair cover names"));
			CoverList.ParseIntoArray(Names, TEXT(","), true);
			if (Names.Num() != 4 || !Names.IsValidIndex(PairIndex) || Names[PairIndex].IsEmpty())
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalHybridV1] invalid cover list for pair %d"), PairIndex);
			CoverName = Names[PairIndex];
		}
		ADSimCoverActor* Tree = nullptr;
		for (TActorIterator<ADSimCoverActor> It(GetWorld()); It; ++It)
			if (It->GetName() == CoverName) { Tree = *It; break; }
		const UBodySetup* Body = Tree && Tree->MeshComp && Tree->MeshComp->GetStaticMesh()
			? Tree->MeshComp->GetStaticMesh()->GetBodySetup() : nullptr;
		if (!Body || Body->AggGeom.BoxElems.IsEmpty())
			UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] expected real Hornbeam trunk box not found"));
		const FVector Center = Tree->MeshComp->GetComponentTransform().TransformPosition(Body->AggGeom.BoxElems[0].Center);
		const bool bCoverAttackProbe = FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousCoverAttackProbe"));
		const bool bExposedRouteProbe = FParse::Param(FCommandLine::Get(), TEXT("DSimAutonomousExposedRouteProbe"));
		const float Separation = bCoverAttackProbe ? 250.f : 800.f;
		float LateralOffset = 0.f;
		FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalLateralOffsetCm="), LateralOffset);
		if (!FMath::IsFinite(LateralOffset) || FMath::Abs(LateralOffset) > 1000.f)
			UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] invalid lateral offset %.3f"), LateralOffset);
		const FVector DroneStart(Center.X - (bExposedRouteProbe ? 700.f : Separation), Center.Y + LateralOffset, Center.Z - 100.f);
		const FVector BotStart(Center.X + (bExposedRouteProbe ? -400.f : Separation), Center.Y + LateralOffset,
			Runtime.BotSnapshot.InitialTransform.GetLocation().Z);
		const UBoxComponent* RootBox = Cast<UBoxComponent>(Config.Drone->GetRootComponent());
		const UCapsuleComponent* BotCapsule = Config.Bot->GetCapsuleComponent();
		if (!RootBox || !BotCapsule || GetWorld()->OverlapBlockingTestByChannel(DroneStart, Config.Drone->GetActorQuat(), ECC_WorldStatic,
			FCollisionShape::MakeBox(RootBox->GetScaledBoxExtent())))
			UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] proposed drone start overlaps blocking geometry"));
		if (GetWorld()->OverlapBlockingTestByChannel(BotStart, Config.Bot->GetActorQuat(), ECC_WorldStatic,
			FCollisionShape::MakeCapsule(BotCapsule->GetScaledCapsuleRadius(), BotCapsule->GetScaledCapsuleHalfHeight())))
			UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] proposed bot start overlaps blocking geometry"));
		if (!Config.Drone->SetActorLocation(DroneStart, false, nullptr, ETeleportType::TeleportPhysics) ||
			!Config.Bot->SetActorLocation(BotStart, false, nullptr, ETeleportType::TeleportPhysics))
			UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] failed to place bot or drone"));
		if (bCoverAttackProbe)
		{
			FCollisionQueryParams SightParams;
			SightParams.AddIgnoredActor(Config.Drone);
			SightParams.AddIgnoredActor(Config.Bot);
			FHitResult SightHit;
			const bool bBlocked = GetWorld()->LineTraceSingleByChannel(SightHit, DroneStart, BotStart, ECC_Visibility, SightParams);
			UE_LOG(LogTemp, Display, TEXT("[TacticalSpawnVisibility] offset=%.3f blocked=%d actor=%s start=%s end=%s"),
				LateralOffset, bBlocked ? 1 : 0, *GetNameSafe(SightHit.GetActor()), *DroneStart.ToString(), *BotStart.ToString());
			if (bHybridMediumV1 && bBlocked)
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalHybridV1] pair=%d initial route is not exposed; hit=%s"), PairIndex, *GetNameSafe(SightHit.GetActor()));
		}
		if (bCoverAttackProbe)
		{
			if (UCharacterMovementComponent* Movement = Config.Bot->GetCharacterMovement())
			{
				float RequestedSpeed = 200.f;
				FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalBotSpeedCmS="), RequestedSpeed);
				const float OriginalSpeed = Movement->MaxWalkSpeed;
				if (RequestedSpeed >= 0.f && FMath::IsFinite(RequestedSpeed)) Movement->MaxWalkSpeed = RequestedSpeed;
				if (RequestedSpeed == 0.f)
				{
					Movement->MinAnalogWalkSpeed = 0.f;
					Movement->StopMovementImmediately();
				}
				UE_LOG(LogTemp, Display, TEXT("[TacticalBotSpeed] original=%.3f requested=%.3f effective=%.3f"),
					OriginalSpeed, RequestedSpeed, Movement->MaxWalkSpeed);
			}
		}
		if (!IsValid(Runtime.GoalSnapshot.Actor))
			UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] goal snapshot missing"));
		{
			const FVector GoalStart = Runtime.GoalSnapshot.InitialTransform.GetLocation();
			float TacticalGoalDistance = 1200.f;
			FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalGoalDistanceCm="), TacticalGoalDistance);
			if (!FMath::IsFinite(TacticalGoalDistance) || TacticalGoalDistance < 1200.f || TacticalGoalDistance > 5000.f)
				UE_LOG(LogTemp, Fatal, TEXT("[TacticalGoalV2] invalid goal distance %.3f"), TacticalGoalDistance);
			const FVector ProbeGoal(bExposedRouteProbe && FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalGoalV2"))
				? Center.X + TacticalGoalDistance : GoalStart.X, Center.Y + LateralOffset, GoalStart.Z);
			UNavigationSystemV1* Nav = UNavigationSystemV1::GetCurrent(GetWorld());
			FNavLocation BotNav, GoalNav;
			const bool bProjected = Nav && Nav->ProjectPointToNavigation(BotStart, BotNav, FVector(300, 300, 500)) &&
				Nav->ProjectPointToNavigation(ProbeGoal, GoalNav, FVector(300, 300, 500));
			if (bProjected && FVector::Dist2D(BotStart, BotNav.Location) > 100.f)
				UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] bot start projects too far from the navigable surface"));
			UNavigationPath* Path = bProjected ? UNavigationSystemV1::FindPathToLocationSynchronously(
				GetWorld(), BotNav.Location, GoalNav.Location) : nullptr;
			if (!Path || !Path->IsValid() || Path->IsPartial())
				UE_LOG(LogTemp, Fatal, TEXT("[AutonomousHornbeamProbe] aligned bot-goal path is unreachable"));
			if (bHybridMediumV1)
			{
				const FVector Away = (Tree->GetActorLocation() - DroneStart).GetSafeNormal2D();
				const FVector Candidate = Tree->GetActorLocation() + Away * 300.f;
				FNavLocation CoverNav;
				const bool bCoverProjected = Nav && Nav->ProjectPointToNavigation(Candidate, CoverNav, FVector(100, 100, 300)) &&
					FVector::Dist2D(Candidate, CoverNav.Location) <= 75.f;
				UNavigationPath* CoverPath = bCoverProjected ? UNavigationSystemV1::FindPathToLocationSynchronously(
					GetWorld(), BotNav.Location, CoverNav.Location) : nullptr;
				UNavigationPath* ExitPath = bCoverProjected ? UNavigationSystemV1::FindPathToLocationSynchronously(
					GetWorld(), CoverNav.Location, GoalNav.Location) : nullptr;
				FCollisionQueryParams CoverSight(SCENE_QUERY_STAT(DSimTacticalHybridCover), false);
				CoverSight.bTraceComplex = false;
				CoverSight.AddIgnoredActor(Config.Drone);
				FHitResult ProtectedHit;
				const FVector ProtectedPoint(CoverNav.Location.X, CoverNav.Location.Y, BotStart.Z);
				GetWorld()->LineTraceSingleByChannel(ProtectedHit, DroneStart, ProtectedPoint, ECC_Visibility, CoverSight);
				const bool bCoverPath = CoverPath && CoverPath->IsValid() && !CoverPath->IsPartial();
				const bool bExitPath = ExitPath && ExitPath->IsValid() && !ExitPath->IsPartial();
				UE_LOG(LogTemp, Display, TEXT("[TacticalHybridV1Geometry] pair=%d cover=%s bot=%s drone=%s goal=%s protected=%s projected=%d cover_path=%d exit_path=%d sight_hit=%s"),
					PairIndex, *CoverName, *BotStart.ToString(), *DroneStart.ToString(), *ProbeGoal.ToString(),
					*ProtectedPoint.ToString(), bCoverProjected ? 1 : 0, bCoverPath ? 1 : 0, bExitPath ? 1 : 0,
					*GetNameSafe(ProtectedHit.GetActor()));
				if (!bCoverProjected || !bCoverPath || !bExitPath || ProtectedHit.GetActor() != Tree)
					UE_LOG(LogTemp, Fatal, TEXT("[TacticalHybridV1] pair=%d failed protected route qualification"), PairIndex);
			}
			Runtime.GoalSnapshot.Actor->SetActorLocation(ProbeGoal, false, nullptr, ETeleportType::TeleportPhysics);
			if (ADSimCharacterAIController* Controller = Cast<ADSimCharacterAIController>(Config.Bot->GetController()))
			{
				if (UBlackboardComponent* Blackboard = Controller->GetBlackboardComponent())
					Blackboard->SetValueAsVector(AIBlackboardKeys::GoalLocation, ProbeGoal);
				if (IsValid(Controller->RLComp)) Controller->RLComp->SetGoalPosition(ProbeGoal);
			}
		}
		UE_LOG(LogTemp, Display, TEXT("[AutonomousHornbeamProbe] episode=%d cover_attack=%d exposed_route=%d tree=%s trunk=%s drone_start=%s bot_start=%s goal=%s"),
			Runtime.CurrentEpisodeId, bCoverAttackProbe ? 1 : 0, bExposedRouteProbe ? 1 : 0, *GetNameSafe(Tree), *Center.ToString(), *DroneStart.ToString(), *BotStart.ToString(),
			Runtime.GoalSnapshot.Actor ? *Runtime.GoalSnapshot.Actor->GetActorLocation().ToString() : TEXT("none"));
		if (bHybridMediumV1)
			UE_LOG(LogTemp, Display, TEXT("[TacticalHybridV1] pair=%d cover=%s bot=%s drone=%s goal=%s"), PairIndex,
				*CoverName, *Config.Bot->GetActorLocation().ToString(), *Config.Drone->GetActorLocation().ToString(),
				Runtime.GoalSnapshot.Actor ? *Runtime.GoalSnapshot.Actor->GetActorLocation().ToString() : TEXT("none"));
	}
	if (bUseScenarioSeed && ScenarioJitter > 0.0f && IsValid(Config.Drone) &&
		(ScenarioDifficulty.IsEmpty() || ScenarioDifficultyPairs.Contains(PairIndex)))
	{
		FRandomStream SpawnStream(Runtime.EpisodeScenarioSeed ^ 0x31B7D5);
		const FVector Offset(SpawnStream.FRandRange(-ScenarioJitter, ScenarioJitter),
			SpawnStream.FRandRange(-ScenarioJitter, ScenarioJitter), 0.0f);
		Config.Drone->SetActorLocation(Config.Drone->GetActorLocation() + Offset, false, nullptr, ETeleportType::TeleportPhysics);
		UE_LOG(LogTemp, Display, TEXT("[ScenarioSeed] episode=%d drone_spawn_offset=%s"),
			Runtime.CurrentEpisodeId, *Offset.ToString());
	}

	ConfigureDroneForPair(PairIndex);

	const FString TrainingFile = BuildTrainingDataFileName(Config, Runtime.CurrentEpisodeId);

	if (Runtime.ActiveAlgorithm)
	{
		Runtime.ActiveAlgorithm->SetEpisodeSummaryContext(
			RunId,
			PairIndex,
			Config.ArenaId,
			Config.StateRepresentationMode,
			TrainingFile
		);

		Runtime.ActiveAlgorithm->StartEpisode(Runtime.CurrentEpisodeId);
	}
	if (IsValid(Config.Bot))
	{
		UDSimBotAgentComponent* Agent = Config.Bot->FindComponentByClass<UDSimBotAgentComponent>();
		if (!Agent)
		{
			Agent = NewObject<UDSimBotAgentComponent>(Config.Bot);
			Agent->RegisterComponent();
		}
		if (Config.PolicyBackendClass)
		{
			if (!IsValid(Runtime.ActivePolicyBackend) || Runtime.ActivePolicyBackend->GetClass() != Config.PolicyBackendClass)
				Runtime.ActivePolicyBackend = NewObject<UDSimPolicyBackend>(Agent, Config.PolicyBackendClass);
			if (bSharedQLearner)
			{
				UDSimSynchronizedQPolicyBackend* SharedBackend = Cast<UDSimSynchronizedQPolicyBackend>(Runtime.ActivePolicyBackend);
				if (!SharedBackend) UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid collector backend pair=%d"), PairIndex);
				SharedBackend->Initialize(this, PairIndex);
			}
			Runtime.ActivePolicyBackend->ConfigureExternal(Config.PolicyServerUrl, Config.PolicyResponseTimeoutSeconds);
			Runtime.ActivePolicyBackend->SetGymControlled(Config.bGymControlled);
			Agent->SetPolicyBackend(Runtime.ActivePolicyBackend);
		}
		else Agent->SetPolicyBackend(nullptr);
		Agent->SetObservationVersion(Config.ObservationVersion);
		Agent->SetRewardSchemaVersion(Config.RewardSchemaVersion);
		Agent->SetStableCoverEnabled(Config.bStableCover);
		FDSimStepId InitialId;
		InitialId.Agent.RunId = RunId;
		InitialId.Agent.PairIndex = PairIndex;
		InitialId.Agent.ArenaId = Config.ArenaId;
		InitialId.EpisodeId = Runtime.CurrentEpisodeId;
		Agent->BeginEpisode(InitialId, Runtime.ActiveAlgorithm);
		if (!FixedActionBudgets.IsEmpty() || FParse::Param(FCommandLine::Get(), TEXT("DSimFixedTrainingPilot")) ||
			DSimTacticalTabularEnabled() ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyPilot")) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyTwoArenaPilot")) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyFourArenaPilot")) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimHybridTacticalMediumPilot")))
		{
			Agent->OnTransitionCompleted.RemoveAll(this);
			Agent->OnTransitionCompleted.AddUObject(this, &ADSimSimulationManager::HandleFixedWorkloadTransition);
		}
	}
	if (Config.bGymControlled && IsValid(Config.Bot))
	{
		if (ADSimCharacterAIController* Controller = Cast<ADSimCharacterAIController>(Config.Bot->GetController()))
		{
			Controller->StopMovement();
			if (UBlackboardComponent* Blackboard = Controller->GetBlackboardComponent())
				Blackboard->SetValueAsEnum(AIBlackboardKeys::CurrentBotAction, static_cast<uint8>(EBotAction::None));
		}
	}

	StartPairLogic(PairIndex);
	if (DSimTacticalTabularEnabled() && FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularTimeoutProbe")))
	{
		// Separate physical diagnostic: let the real BT actions and world timer run,
		// but keep the reachable study goal out of reach during this one episode.
		if (UCharacterMovementComponent* Movement = IsValid(Config.Bot) ? Config.Bot->GetCharacterMovement() : nullptr)
			Movement->MaxWalkSpeed = 1.0f;
		if (IsValid(Config.Drone))
		{
			Config.Drone->StopAutopilotLogic();
			if (UStateTreeComponent* Tree = Config.Drone->FindComponentByClass<UStateTreeComponent>())
				Tree->StopLogic(TEXT("Tactical tabular timeout diagnostic"));
		}
		UE_LOG(LogTemp, Display, TEXT("[TacticalTabularTimeoutProbe] pair=%d episode=%d bot_speed=1 drone_logic_stopped=1 timer=%.3f"),
			PairIndex, Runtime.CurrentEpisodeId, Config.EpisodeTimeoutSeconds);
	}
	if (bSharedQLearner && SharedQ.IsBlocked(PairIndex)) SetPairBrainPaused(PairIndex, true);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimFixedTimeoutProbe")) && IsValid(Config.Bot))
	{
		// Isolate the world-timer boundary from goal movement and policy decisions.
		// This diagnostic does not change ordinary training behavior.
		if (ADSimCharacterAIController* Controller = Cast<ADSimCharacterAIController>(Config.Bot->GetController()))
			Controller->StopEpisodeLogic();
	}

	GetWorldTimerManager().ClearTimer(Runtime.TimeoutTimerHandle);

	FTimerDelegate TimeoutDelegate;
	TimeoutDelegate.BindUObject(this, &ADSimSimulationManager::HandleEpisodeTimeout, PairIndex);
	// TimerManager begins ticking one frame after a BeginPlay timer scheduled at
	// world time zero. Only the opt-in fixed clock compensates that first frame;
	// later episode timers already start on a running world tick.
	const float InitialFixedFrame = bQuantizeFixedTimers && RequestedFixedSimulationFPS > 0 &&
		GetWorld() && FMath::IsNearlyZero(GetWorld()->GetTimeSeconds())
		? 1.0f / RequestedFixedSimulationFPS : 0.0f;
	Runtime.TimeoutInitialFrameAdjustment = InitialFixedFrame;

	GetWorldTimerManager().SetTimer(
		Runtime.TimeoutTimerHandle,
		TimeoutDelegate,
		bQuantizeFixedTimers ? FMath::Max(0.0f, Config.EpisodeTimeoutSeconds - InitialFixedFrame - 0.0001f) : Config.EpisodeTimeoutSeconds,
		false
	);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimFixedTimeoutProbe")))
		UE_LOG(LogTemp, Display, TEXT("[TimeoutProbe] phase=scheduled pair=%d episode=%d world=%.9f manager_start=%.9f fixed_steps=%lld configured=%.6f timer_remaining=%.9f"),
			PairIndex, Runtime.CurrentEpisodeId, GetWorld()->GetTimeSeconds(), Runtime.EpisodeStartedAt,
			FixedWorldSteps, Config.EpisodeTimeoutSeconds, GetWorldTimerManager().GetTimerRemaining(Runtime.TimeoutTimerHandle));
	// Hold the freshly restored actors until Python supplies the first action.
	if (Config.bGymControlled) SetPairDecisionPaused(PairIndex, true);
}

void ADSimSimulationManager::FinishEpisodeForPair(int32 PairIndex, EDSimEpisodeFinishReason FinishReason)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_FinishEpisodeForPair);
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex))
	{
		return;
	}

	FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];

	if (!Runtime.bEpisodeRunning)
	{
		return;
	}

	Runtime.bEpisodeRunning = false;
	const float TimerElapsedAtFinish = GetWorldTimerManager().GetTimerElapsed(Runtime.TimeoutTimerHandle);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimPPOActiveTimerClock")))
	{
		if (TimerElapsedAtFinish < 0.f || !Config.bGymControlled || RequestedFixedSimulationFPS != 60)
			UE_LOG(LogTemp, Fatal, TEXT("[PPOClock] Missing active timer or invalid fixed Gym configuration"));
		Runtime.PPOActiveTimerSecondsAtFinish = static_cast<double>(TimerElapsedAtFinish) + Runtime.TimeoutInitialFrameAdjustment;
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimGymPauseTrace")))
	{
		const double WorldNow = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
		const double OpenPause = Runtime.bDecisionPaused ? WorldNow - Runtime.PauseBeganAt : 0.0;
		UE_LOG(LogTemp, Display, TEXT("[GymTimingLedger] event=terminal run=%d pair=%d episode=%d frame=%llu world=%.9f start=%.9f paused_total=%.9f open_pause=%.9f active_world=%.9f timer_elapsed=%.9f timer_remaining=%.9f reason=%d"),
			RunId, PairIndex, Runtime.CurrentEpisodeId, static_cast<unsigned long long>(GFrameCounter), WorldNow,
			Runtime.EpisodeStartedAt, Runtime.PausedWorldSeconds, OpenPause,
			WorldNow - Runtime.EpisodeStartedAt - Runtime.PausedWorldSeconds - OpenPause,
			GetWorldTimerManager().GetTimerElapsed(Runtime.TimeoutTimerHandle),
			GetWorldTimerManager().GetTimerRemaining(Runtime.TimeoutTimerHandle), static_cast<int32>(FinishReason));
		Runtime.GymTimingLedgerRows += FString::Printf(TEXT("terminal,%d,%d,%d,%llu,%.9f,%.9f,%.9f,%.9f,%.9f\n"),
			RunId, PairIndex, Runtime.CurrentEpisodeId, static_cast<unsigned long long>(GFrameCounter), WorldNow,
			TimerElapsedAtFinish, GetWorldTimerManager().GetTimerRemaining(Runtime.TimeoutTimerHandle),
			Runtime.PausedWorldSeconds, WorldNow - Runtime.EpisodeStartedAt - Runtime.PausedWorldSeconds - OpenPause);
		const FString TimingFile = BuildRunDirectory() /
			FString::Printf(TEXT("gym_timing_pair_%02d_ep_%03d.csv"), PairIndex, Runtime.CurrentEpisodeId);
		if (!FFileHelper::SaveStringToFile(Runtime.GymTimingLedgerRows, *TimingFile))
			UE_LOG(LogTemp, Error, TEXT("[PPOClock] Could not write timing ledger %s"), *TimingFile);
	}
	if (bTraceFixedSteps)
		FixedEventTraceRows += FString::Printf(TEXT("%lld,%d,%d,terminal_%d,,,,0,0,0,0\n"),
			FixedWorldSteps, PairIndex, Runtime.CurrentEpisodeId, static_cast<int32>(FinishReason));

	GetWorldTimerManager().ClearTimer(Runtime.TimeoutTimerHandle);
	SetPairBrainPaused(PairIndex, false);
	SetPairDecisionPaused(PairIndex, false);

	StopPairLogic(PairIndex);

	bool bFinishedByAgent = false;
	if (IsValid(Config.Bot))
	{
		if (UDSimBotAgentComponent* Agent = Config.Bot->FindComponentByClass<UDSimBotAgentComponent>())
		{
			bFinishedByAgent = Agent->FinishEpisode(FinishReason);
			if (bFinishedByAgent) Runtime.LastEpisodeResult = Agent->GetLastEpisodeResult();
		}
	}
	if (!bFinishedByAgent && Runtime.ActiveAlgorithm) Runtime.ActiveAlgorithm->EndEpisode(FinishReason);
	if (bSharedQLearner)
	{
		const double Remaining = Runtime.LastEpisodeResult.UnassignedReward - Runtime.SharedQAttributedTerminalReward;
		SharedRewardRows += FString::Printf(TEXT("%d,%d,%.9f,%.9f,%.9f\n"), PairIndex, Runtime.CurrentEpisodeId,
			Runtime.LastEpisodeResult.UnassignedReward, Runtime.SharedQAttributedTerminalReward, Remaining);
		SharedQUnattributedRewardTotal += Remaining;
	}
	if (FinishReason == EDSimEpisodeFinishReason::ExternalPolicyError)
		RecordPerformanceError(PairIndex, TEXT("ExternalPolicyError"), TEXT("Episode terminated by external policy"));

	SavePairOutputs(PairIndex, FinishReason);
	Runtime.TotalExecutedActions += Runtime.LastEpisodeResult.CompletedActions;
	if (SharedQActionBudgets.IsValidIndex(PairIndex))
	{
		if (Runtime.TotalExecutedActions > SharedQActionBudgets[PairIndex])
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Accepted actions exceed exact budget pair=%d"), PairIndex);
		if (Runtime.TotalExecutedActions == SharedQActionBudgets[PairIndex])
			Config.EpisodesCount = Runtime.CompletedEpisodes + 1;
	}
	if (!FixedActionBudgets.IsEmpty() && Runtime.TotalExecutedActions != Runtime.FixedObservedTransitions)
		UE_LOG(LogTemp, Fatal, TEXT("[FixedWorkload] Pair %d transition/action count mismatch: %lld/%lld"),
			PairIndex, Runtime.FixedObservedTransitions, Runtime.TotalExecutedActions);
	if (!FixedActionBudgets.IsEmpty() && Runtime.TotalExecutedActions > FixedActionBudgets[PairIndex])
		UE_LOG(LogTemp, Fatal, TEXT("[FixedWorkload] Pair %d exceeded exact action quota"), PairIndex);
	switch (FinishReason)
	{
	case EDSimEpisodeFinishReason::GoalReached: ++Runtime.GoalReachedCount; break;
	case EDSimEpisodeFinishReason::BotKilledByDrone: ++Runtime.BotKilledCount; break;
	case EDSimEpisodeFinishReason::DroneCrashed: ++Runtime.DroneCrashedCount; break;
	case EDSimEpisodeFinishReason::Timeout: ++Runtime.TimeoutCount; break;
	default: break;
	}
	if (FinishReason == EDSimEpisodeFinishReason::ExternalPolicyError)
	{
		Runtime.bPairFinished = true;
		if (AreAllPairsFinished()) StopExperiment();
		return;
	}

	Runtime.CompletedEpisodes++;
	Runtime.CompletedSimulationSeconds += FParse::Param(FCommandLine::Get(), TEXT("DSimPPOActiveTimerClock"))
		? Runtime.PPOActiveTimerSecondsAtFinish
		: GetWorld() ? FMath::Max(0.0, static_cast<double>(GetWorld()->GetTimeSeconds() - Runtime.EpisodeStartedAt - Runtime.PausedWorldSeconds)) : 0.0;
	bool bEpisodeBarrierPublished = false;
	if (bSharedQLearner && !bSharedQEvaluationOnly)
	{
		if (!SharedQ.SetSimulationSeconds(PairIndex, Runtime.CompletedSimulationSeconds))
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid simulation-time progress pair=%d"), PairIndex);
		if (!SharedQ.CompleteEpisode(PairIndex, Runtime.CurrentEpisodeId, FPlatformTime::Seconds()))
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid episode completion pair=%d episode=%d"), PairIndex, Runtime.CurrentEpisodeId);
		const double RemainingUnattributed = Runtime.LastEpisodeResult.UnassignedReward - Runtime.SharedQAttributedTerminalReward;
		if (!FMath::IsNearlyZero(RemainingUnattributed))
			UE_LOG(LogTemp, Warning, TEXT("[SharedQ] Terminal reward outside executed transitions pair=%d episode=%d amount=%.6f"),
				PairIndex, Runtime.CurrentEpisodeId, RemainingUnattributed);
		if (Runtime.CompletedEpisodes >= Config.EpisodesCount &&
			!SharedQ.FinishCollector(PairIndex, FPlatformTime::Seconds()))
			UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Failed to close collector pair=%d"), PairIndex);
		if (SharedQ.CanSynchronize())
		{
			SynchronizeSharedPolicy();
			bEpisodeBarrierPublished = true;
		}
	}
	if (!FixedActionBudgets.IsEmpty() && Runtime.TotalExecutedActions == FixedActionBudgets[PairIndex])
		Config.EpisodesCount = Runtime.CompletedEpisodes;
	if (bStoppingExperiment) return;

	if (Runtime.CompletedEpisodes >= Config.EpisodesCount)
	{
		Runtime.bPairFinished = true;

		if (AreAllPairsFinished())
		{
			StopExperiment();
		}

		return;
	}

	// Collect additional episodes on the current snapshot until this collector
	// reaches its quota. A published barrier has already scheduled the next episode.
	if (!Config.bGymControlled && !bEpisodeBarrierPublished &&
		(!bSharedQLearner || !bSharedQEpisodeBarrier || bSharedQEvaluationOnly ||
		 !IsSynchronizedPolicyBlocked(PairIndex)))
		ScheduleNextEpisodeForPair(PairIndex);
}

void ADSimSimulationManager::HandleFixedWorkloadTransition(const FDSimStepResult& Result)
{
	const int32 PairIndex = Result.Id.Agent.PairIndex;
	if ((FixedActionBudgets.IsEmpty() && !FParse::Param(FCommandLine::Get(), TEXT("DSimFixedTrainingPilot")) &&
		!DSimTacticalTabularEnabled() &&
		!FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyPilot")) &&
		!FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyTwoArenaPilot")) &&
		!FParse::Param(FCommandLine::Get(), TEXT("DSimHybridGoalOnlyFourArenaPilot")) &&
		!FParse::Param(FCommandLine::Get(), TEXT("DSimHybridTacticalMediumPilot"))) || !PairRuntimes.IsValidIndex(PairIndex) ||
		!PairConfigs.IsValidIndex(PairIndex)) return;
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
	if (Result.Id.Agent.RunId != RunId || Result.Id.EpisodeId != Runtime.CurrentEpisodeId ||
		Result.Action.Kind != EDSimActionKind::Discrete || Result.Action.DiscreteAction == EBotAction::None)
		UE_LOG(LogTemp, Fatal, TEXT("[FixedWorkload] Stale or invalid transition pair=%d"), PairIndex);
	++Runtime.FixedObservedTransitions;
	if (bTraceFixedSteps)
	{
		FString Values;
		for (float Value : Result.Observation.Values) { if (!Values.IsEmpty()) Values += TEXT("|"); Values += FString::SanitizeFloat(Value); }
		FixedTransitionTraceRows += FString::Printf(TEXT("%lld,%d,%d,%d,%d,%.9f,%d,%d,%d,%s\n"),
			FixedWorldSteps, PairIndex, Result.Id.EpisodeId, Result.Id.StepIndex,
			static_cast<int32>(Result.Action.DiscreteAction), Result.Reward,
			Result.bTerminated ? 1 : 0, Result.bTruncated ? 1 : 0, Result.bCoverReached ? 1 : 0, *Values);
	}
	if (FixedActionBudgets.IsEmpty()) return;
	if (Runtime.FixedObservedTransitions > FixedActionBudgets[PairIndex])
		UE_LOG(LogTemp, Fatal, TEXT("[FixedWorkload] Duplicate/extra transition pair=%d"), PairIndex);
	if (Runtime.bEpisodeRunning && Runtime.FixedObservedTransitions == FixedActionBudgets[PairIndex]) SetPairBrainPaused(PairIndex, true);
}

bool ADSimSimulationManager::IsFixedWorkloadQuotaReached(int32 PairIndex) const
{
	return FixedActionBudgets.IsValidIndex(PairIndex) && PairRuntimes.IsValidIndex(PairIndex) &&
		PairRuntimes[PairIndex].FixedObservedTransitions >= FixedActionBudgets[PairIndex];
}

bool ADSimSimulationManager::IsSynchronizedPolicyBlocked(int32 PairIndex) const
{
	const FDSimSyncQCollector* Collector = bSharedQLearner ? SharedQ.GetCollector(PairIndex) : nullptr;
	return bSharedQLearner && (SharedQ.IsBlocked(PairIndex) ||
		(SharedQActionBudgets.IsValidIndex(PairIndex) && Collector &&
			Collector->ExecutedActions >= SharedQActionBudgets[PairIndex]));
}

bool ADSimSimulationManager::IsSynchronizedBarrierWaiting(int32 PairIndex) const
{
	return bSharedQLearner && SharedQ.IsBlocked(PairIndex);
}

bool ADSimSimulationManager::WouldSynchronizedActionReachBudget(int32 PairIndex, int32 AdditionalCompletedActions) const
{
	const FDSimSyncQCollector* Collector = bSharedQLearner ? SharedQ.GetCollector(PairIndex) : nullptr;
	return AdditionalCompletedActions >= 0 && SharedQActionBudgets.IsValidIndex(PairIndex) && Collector &&
		Collector->ExecutedActions + AdditionalCompletedActions >= SharedQActionBudgets[PairIndex];
}

int32 ADSimSimulationManager::GetSynchronizedPolicyVersion(int32 PairIndex) const
{
	const FDSimSyncQCollector* Collector = bSharedQLearner ? SharedQ.GetCollector(PairIndex) : nullptr;
	return Collector ? Collector->PolicyVersion : INDEX_NONE;
}

bool ADSimSimulationManager::SelectSynchronizedAction(int32 PairIndex, const FDSimObservation& Observation, EBotAction& OutAction)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_ManagerSelect);
	if (!bSharedQLearner || !SharedQStreams.Contains(PairIndex)) return false;
	int32 State = 0;
	if (!FDSimSynchronizedQCore::StateFromObservation(Observation, State, SharedQStateVersion))
	{
		RecordPerformanceError(PairIndex, TEXT("SharedQObservation"), TEXT("Nonfinite or invalid schema"));
		return false;
	}
	// Diagnostic control: keep the environment action sequence independent of
	// learned Q values while retaining the real transition/barrier machinery.
	if (bSharedQScriptedControl)
	{
		if (SharedQ.IsBlocked(PairIndex)) return false;
		OutAction = EBotAction::TowardGoal;
		return true;
	}
	const bool bSelected = SharedQ.SelectAction(PairIndex, State, bSharedQEvaluationOnly ? 0.0f : SharedQEpsilon,
		SharedQStreams.FindChecked(PairIndex), OutAction);
	if (bSelected && FParse::Param(FCommandLine::Get(), TEXT("DSimSharedQActionAudit")))
	{
		UE_LOG(LogTemp, Display, TEXT("[SharedQActionAudit] pair=%d episode=%d world=%.6f state=%d policy=%d q_goal=%.9g q_cover=%.9g q_random=%.9g action=%d goal_x=%.6f goal_y=%.6f cover_available=%.6f cover_between=%.6f"),
			PairIndex, PairRuntimes.IsValidIndex(PairIndex) ? PairRuntimes[PairIndex].CurrentEpisodeId : 0,
			GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0f, State, GetSynchronizedPolicyVersion(PairIndex),
			SharedQ.GetPolicyQ(PairIndex, State, EBotAction::TowardGoal),
			SharedQ.GetPolicyQ(PairIndex, State, EBotAction::TowardCover),
			SharedQ.GetPolicyQ(PairIndex, State, EBotAction::RandomMove),
			static_cast<int32>(OutAction),
			Observation.Values.IsValidIndex(0) ? Observation.Values[0] : 0.0f,
			Observation.Values.IsValidIndex(1) ? Observation.Values[1] : 0.0f,
			Observation.Values.IsValidIndex(10) ? Observation.Values[10] : 0.0f,
			Observation.Values.IsValidIndex(12) ? Observation.Values[12] : 0.0f);
	}
	return bSelected;
}

void ADSimSimulationManager::LogSynchronizedActionStage(int32 PairIndex, int32 EpisodeId, int32 StepIndex, const TCHAR* Stage)
{
	if (!bSharedQLearner || !PairRuntimes.IsValidIndex(PairIndex) || !Stage) return;
	if (FCString::Strcmp(Stage, TEXT("ActionAccepted")) == 0)
		++PairRuntimes[PairIndex].SharedQAcceptedActions;
	SharedActionLifecycleRows += FString::Printf(TEXT("%d,%d,%d,%s,%d,%.9f\n"),
		PairIndex, EpisodeId, StepIndex, Stage, GetSynchronizedPolicyVersion(PairIndex),
		GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0f);
}

float ADSimSimulationManager::GetSynchronizedTerminalReward(EDSimEpisodeFinishReason Reason) const
{
	return FDSimSynchronizedQCore::TerminalReward(Reason);
}

void ADSimSimulationManager::RecordSynchronizedTransition(const FDSimStepResult& Result, int32 DecisionPolicyVersion, float AttributedUnassignedReward)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_CollectTransition);
	if (!bSharedQLearner) return;
	if (bSharedQEvaluationOnly) return;
	const int32 PairIndex = Result.Id.Agent.PairIndex;
	int32 State = 0, NextState = 0;
	if (!PairRuntimes.IsValidIndex(PairIndex) || Result.Id.Agent.RunId != RunId ||
		Result.Id.EpisodeId != PairRuntimes[PairIndex].CurrentEpisodeId || Result.bAborted ||
		!FMath::IsFinite(AttributedUnassignedReward) ||
		DecisionPolicyVersion != GetSynchronizedPolicyVersion(PairIndex) ||
		!FDSimSynchronizedQCore::StateFromObservation(Result.StartObservation, State, SharedQStateVersion) ||
		!FDSimSynchronizedQCore::StateFromObservation(Result.Observation, NextState, SharedQStateVersion))
		UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Invalid/stale transition pair=%d episode=%d step=%d"), PairIndex, Result.Id.EpisodeId, Result.Id.StepIndex);
	FDSimSyncQTransition Transition;
	Transition.PairIndex = PairIndex;
	Transition.EpisodeId = Result.Id.EpisodeId;
	Transition.StepIndex = Result.Id.StepIndex;
	Transition.State = State;
	Transition.Action = Result.Action.DiscreteAction;
	Transition.Reward = Result.Reward;
	Transition.NextState = NextState;
	Transition.bTerminal = Result.bTerminated || Result.bTruncated;
	const FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
	const double SimSeconds = Runtime.CompletedSimulationSeconds + (GetWorld()
		? FMath::Max(0.0, static_cast<double>(GetWorld()->GetTimeSeconds() - Runtime.EpisodeStartedAt - Runtime.PausedWorldSeconds)) : 0.0);
	if (!SharedQ.SetSimulationSeconds(PairIndex, SimSeconds))
		UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Nonmonotonic simulation time pair=%d"), PairIndex);
	if (!SharedQ.Record(Transition, FPlatformTime::Seconds()))
		UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Duplicate, invalid, or over-quota transition pair=%d episode=%d step=%d"), PairIndex, Transition.EpisodeId, Transition.StepIndex);
	LogSynchronizedActionStage(PairIndex, Transition.EpisodeId, Transition.StepIndex, TEXT("Finalized"));
	if (SharedQActionBudgets.IsValidIndex(PairIndex) && SharedQ.GetCollector(PairIndex)->ExecutedActions > SharedQActionBudgets[PairIndex])
		UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Extra executed action pair=%d"), PairIndex);
	PairRuntimes[PairIndex].SharedQAttributedTerminalReward += AttributedUnassignedReward;
	SharedTransitionRows += FString::Printf(TEXT("%d,%d,%d,%d,%d,%d,%.9f,%d,%d,%.9f,%.9f,%.9f,%.9f,%.9f\n"),
		PairIndex, Transition.EpisodeId, Transition.StepIndex, DecisionPolicyVersion, Transition.State,
		static_cast<int32>(Transition.Action), Transition.Reward, Transition.NextState,
		Transition.bTerminal ? 1 : 0, GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0f,
		Result.StartObservation.Values[0], Result.StartObservation.Values[1],
		Result.Observation.Values[0], Result.Observation.Values[1]);
	if (IsSynchronizedPolicyBlocked(PairIndex) && PairRuntimes[PairIndex].bEpisodeRunning) SetPairBrainPaused(PairIndex, true);
	if (SharedQ.CanSynchronize() && !Transition.bTerminal) SynchronizeSharedPolicy();
}

void ADSimSimulationManager::SynchronizeSharedPolicy()
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_BarrierPhase);
	if (!bSharedQLearner || !SharedQ.CanSynchronize()) return;
	const double Started = FPlatformTime::Seconds();
	if (!SharedQ.Synchronize(Started)) UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Barrier rejected"));
	const double CoreCompleted = FPlatformTime::Seconds();
	for (const FDSimSyncQTransition& Transition : SharedQ.GetLastCommittedBatch())
		LogSynchronizedActionStage(Transition.PairIndex, Transition.EpisodeId, Transition.StepIndex, TEXT("Committed"));
	const double CommitLogged = FPlatformTime::Seconds();
	if (!WriteSharedQCheckpoint()) UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Atomic checkpoint save failed"));
	const double CheckpointCompleted = FPlatformTime::Seconds();
	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (!PairConfigs[PairIndex].bEnabled) continue;
		const FDSimSyncQCollector* Collector = SharedQ.GetCollector(PairIndex);
		if (!Collector) UE_LOG(LogTemp, Fatal, TEXT("[SharedQ] Missing collector pair=%d"), PairIndex);
		SharedBarrierRows += FString::Printf(TEXT("%d,%lld,%.9f,%d,%lld,%d,%.9f\n"),
			SharedQ.GetPolicyVersion(), SharedQ.GetAppliedTransitions(), FPlatformTime::Seconds() - Started,
			PairIndex, Collector->ExecutedActions, Collector->CompletedEpisodes, Collector->TotalWaitSeconds);
		if (PairRuntimes.IsValidIndex(PairIndex) && PairRuntimes[PairIndex].bEpisodeRunning && !IsSynchronizedPolicyBlocked(PairIndex))
			SetPairBrainPaused(PairIndex, false);
		if (bSharedQEpisodeBarrier && PairRuntimes.IsValidIndex(PairIndex) &&
			!PairRuntimes[PairIndex].bEpisodeRunning && !PairRuntimes[PairIndex].bPairFinished &&
			PairRuntimes[PairIndex].CompletedEpisodes < PairConfigs[PairIndex].EpisodesCount &&
			!PairConfigs[PairIndex].bGymControlled)
			ScheduleNextEpisodeForPair(PairIndex);
	}
	const double DistributionCompleted = FPlatformTime::Seconds();
	SharedBarrierPhaseRows += FString::Printf(TEXT("%d,%lld,%.9f,%.9f,%.9f,%.9f,%.9f\n"),
		SharedQ.GetPolicyVersion(), SharedQ.GetAppliedTransitions(), CoreCompleted - Started,
		CommitLogged - CoreCompleted, CheckpointCompleted - CommitLogged, DistributionCompleted - CheckpointCompleted,
		DistributionCompleted - Started);
	UE_LOG(LogTemp, Display, TEXT("[SharedQ] barrier=%lld policy=%d applied=%lld wall=%.6f"),
		SharedQ.GetBarrierCount(), SharedQ.GetPolicyVersion(), SharedQ.GetAppliedTransitions(), FPlatformTime::Seconds() - Started);
}

bool ADSimSimulationManager::WriteSharedQCheckpoint()
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SharedQ_WriteCheckpoint);
	const TSharedRef<FJsonObject> Root = MakeShared<FJsonObject>();
	Root->SetNumberField(TEXT("SchemaVersion"), 1);
	Root->SetNumberField(TEXT("StateRepresentationVersion"), SharedQStateVersion);
	Root->SetNumberField(TEXT("RunId"), RunId);
	Root->SetNumberField(TEXT("PolicyVersion"), SharedQ.GetPolicyVersion());
	Root->SetNumberField(TEXT("AppliedTransitions"), static_cast<double>(SharedQ.GetAppliedTransitions()));
	Root->SetStringField(TEXT("BarrierMode"), bSharedQEpisodeBarrier ? TEXT("episodes") : TEXT("transitions"));
	Root->SetNumberField(TEXT("IntervalPerArena"), SharedQInterval);
	Root->SetNumberField(TEXT("Alpha"), SharedQAlpha);
	Root->SetNumberField(TEXT("Gamma"), SharedQGamma);
	Root->SetNumberField(TEXT("Epsilon"), SharedQEpsilon);
	TArray<int32> States;
	SharedQ.GetGlobalTable().GetKeys(States);
	States.Sort();
	TArray<TSharedPtr<FJsonValue>> QEntries;
	FString Canonical;
	for (int32 State : States)
	{
		const TArray<float>& Values = SharedQ.GetGlobalTable().FindChecked(State);
		if (Values.Num() != 3) return false;
		const TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
		Entry->SetNumberField(TEXT("State"), State);
		TArray<TSharedPtr<FJsonValue>> Q;
		for (float Value : Values)
		{
			if (!FMath::IsFinite(Value)) return false;
			Q.Add(MakeShared<FJsonValueNumber>(Value));
			Canonical += FString::Printf(TEXT("%.9g,"), Value);
		}
		Canonical += FString::Printf(TEXT("%d;"), State);
		Entry->SetArrayField(TEXT("Q"), Q);
		QEntries.Add(MakeShared<FJsonValueObject>(Entry));
	}
	Root->SetArrayField(TEXT("QEntries"), QEntries);
	FTCHARToUTF8 Bytes(*Canonical);
	uint8 Digest[FSHA1::DigestSize];
	FSHA1::HashBuffer(Bytes.Get(), Bytes.Length(), Digest);
	const FString TableHash = BytesToHex(Digest, FSHA1::DigestSize);
	Root->SetStringField(TEXT("QHashSHA1"), TableHash);
	TArray<TSharedPtr<FJsonValue>> Collectors;
	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (!PairConfigs[PairIndex].bEnabled) continue;
		const FDSimSyncQCollector* Collector = SharedQ.GetCollector(PairIndex);
		if (!Collector || !Collector->Buffer.IsEmpty()) return false;
		const TSharedRef<FJsonObject> Entry = MakeShared<FJsonObject>();
		Entry->SetNumberField(TEXT("PairIndex"), PairIndex);
		Entry->SetNumberField(TEXT("PolicyVersion"), Collector->PolicyVersion);
		Entry->SetNumberField(TEXT("ExecutedActions"), static_cast<double>(Collector->ExecutedActions));
		Entry->SetNumberField(TEXT("AcceptedActions"), static_cast<double>(PairRuntimes[PairIndex].SharedQAcceptedActions));
		Entry->SetNumberField(TEXT("CommittedUpdates"), static_cast<double>(Collector->CommittedUpdates));
		Entry->SetNumberField(TEXT("CompletedEpisodes"), Collector->CompletedEpisodes);
		Entry->SetNumberField(TEXT("LastEpisode"), Collector->LastEpisode);
		Entry->SetNumberField(TEXT("LastStep"), Collector->LastStep);
		Entry->SetBoolField(TEXT("LastTerminal"), Collector->bLastTerminal);
		Entry->SetBoolField(TEXT("Finished"), Collector->bFinished);
		Entry->SetNumberField(TEXT("PolicyRngState"), SharedQStreams.FindChecked(PairIndex).GetCurrentSeed());
		Entry->SetNumberField(TEXT("EpisodeScenarioSeed"), PairRuntimes[PairIndex].EpisodeScenarioSeed);
		Entry->SetNumberField(TEXT("SimulationSeconds"), Collector->SimulationSeconds);
		Entry->SetNumberField(TEXT("WaitingWallSeconds"), Collector->TotalWaitSeconds);
		Collectors.Add(MakeShared<FJsonValueObject>(Entry));
	}
	Root->SetArrayField(TEXT("Collectors"), Collectors);
	FString Json;
	const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Json);
	if (!FJsonSerializer::Serialize(Root, Writer)) return false;
	const FString Path = BuildRunDirectory() / FString::Printf(TEXT("shared_q_policy_v%04d.json"), SharedQ.GetPolicyVersion());
	const FString Temp = Path + TEXT(".tmp");
	IFileManager::Get().MakeDirectory(*BuildRunDirectory(), true);
	if (FPaths::FileExists(Path) || !FFileHelper::SaveStringToFile(Json, *Temp)) return false;
	if (!IFileManager::Get().Move(*Path, *Temp, false)) return false;
	SharedQFinalHash = TableHash;
	return true;
}

bool ADSimSimulationManager::LoadSharedQCheckpoint(const FString& Path)
{
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *Path) ||
		!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid()) return false;
	double Schema = 0, Version = 0, Updates = 0;
	const TArray<TSharedPtr<FJsonValue>>* Entries = nullptr;
	if (!Root->TryGetNumberField(TEXT("SchemaVersion"), Schema) || Schema != 1 ||
		!Root->TryGetNumberField(TEXT("PolicyVersion"), Version) ||
		!Root->TryGetNumberField(TEXT("AppliedTransitions"), Updates) ||
		!Root->TryGetArrayField(TEXT("QEntries"), Entries) || !Entries) return false;
	double StoredStateVersion = 1;
	Root->TryGetNumberField(TEXT("StateRepresentationVersion"), StoredStateVersion);
	if (StoredStateVersion != SharedQStateVersion) return false;
	TMap<int32, TArray<float>> Table;
	for (const TSharedPtr<FJsonValue>& Item : *Entries)
	{
		const TSharedPtr<FJsonObject> Entry = Item->AsObject();
		if (!Entry.IsValid()) return false;
		double State = 0;
		const TArray<TSharedPtr<FJsonValue>>* Values = nullptr;
		if (!Entry->TryGetNumberField(TEXT("State"), State) || !Entry->TryGetArrayField(TEXT("Q"), Values) ||
			!Values || Values->Num() != 3 || State != FMath::FloorToDouble(State)) return false;
		TArray<float> Q;
		for (const TSharedPtr<FJsonValue>& Value : *Values)
		{
			double Number = 0;
			if (!Value->TryGetNumber(Number) || !FMath::IsFinite(Number)) return false;
			Q.Add(static_cast<float>(Number));
		}
		if (Table.Contains(static_cast<int32>(State))) return false;
		Table.Add(static_cast<int32>(State), Q);
	}
	TArray<int32> States;
	Table.GetKeys(States);
	States.Sort();
	FString Canonical;
	for (int32 State : States)
	{
		for (float Value : Table.FindChecked(State)) Canonical += FString::Printf(TEXT("%.9g,"), Value);
		Canonical += FString::Printf(TEXT("%d;"), State);
	}
	FTCHARToUTF8 Bytes(*Canonical);
	uint8 Digest[FSHA1::DigestSize];
	FSHA1::HashBuffer(Bytes.Get(), Bytes.Length(), Digest);
	FString RecordedHash;
	if (!Root->TryGetStringField(TEXT("QHashSHA1"), RecordedHash) ||
		!RecordedHash.Equals(BytesToHex(Digest, FSHA1::DigestSize), ESearchCase::IgnoreCase)) return false;
	if (!SharedQ.InstallTable(Table, static_cast<int32>(Version), static_cast<int64>(Updates))) return false;
	SharedQInitialHash = RecordedHash;
	return true;
}

bool ADSimSimulationManager::RequestGymReset(int32 PairIndex, int32 RequestedRunId, int32 RequestedEpisodeId)
{
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex) ||
		!PairConfigs[PairIndex].bEnabled || !PairConfigs[PairIndex].bGymControlled) return false;
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
	if (RequestedRunId == RunId && ExperimentState == EDSimExperimentState::Running)
	{
		if (Runtime.bEpisodeRunning)
		{
			if (RequestedEpisodeId == Runtime.CurrentEpisodeId) return true;
			if (RequestedEpisodeId != Runtime.CurrentEpisodeId + 1) return false;
			FinishEpisodeForPair(PairIndex, EDSimEpisodeFinishReason::StoppedManually);
			if (ExperimentState != EDSimExperimentState::Running || Runtime.bPairFinished) return false;
		}
		if (Runtime.bPairFinished || RequestedEpisodeId != Runtime.CompletedEpisodes + 1) return false;
		StartEpisodeForPair(PairIndex);
		return Runtime.bEpisodeRunning;
	}
	if (ExperimentState != EDSimExperimentState::Finished || RequestedRunId <= RunId || RequestedEpisodeId != 1)
		return false;
	const FString NewDirectory = FPaths::ProjectSavedDir() / TEXT("Experiments") /
		FString::Printf(TEXT("Run_%03d"), RequestedRunId);
	if (IFileManager::Get().DirectoryExists(*NewDirectory)) return false;
	RunId = RequestedRunId;
	StartExperiment();
	return PairRuntimes.IsValidIndex(PairIndex) && PairRuntimes[PairIndex].bEpisodeRunning;
}

bool ADSimSimulationManager::IsPairDecisionPaused(int32 PairIndex) const
{
	return PairRuntimes.IsValidIndex(PairIndex) && PairRuntimes[PairIndex].bDecisionPaused;
}

float ADSimSimulationManager::ScenarioRandomForBot(AActor* Bot, float Minimum, float Maximum)
{
	const int32 PairIndex = FindPairIndexByBot(Bot);
	return bUseScenarioSeed && PairRuntimes.IsValidIndex(PairIndex)
		? PairRuntimes[PairIndex].ScenarioStream.FRandRange(Minimum, Maximum)
		: FMath::FRandRange(Minimum, Maximum);
}

void ADSimSimulationManager::SetPairBrainPaused(int32 PairIndex, bool bPaused)
{
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex) ||
		!PairConfigs[PairIndex].bGymControlled) return;
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
	if (Runtime.bBrainPaused == bPaused) return;
	const ADSimCharacter* Bot = PairConfigs[PairIndex].Bot;
	ADSimCharacterAIController* Controller = IsValid(Bot) ? Cast<ADSimCharacterAIController>(Bot->GetController()) : nullptr;
	UBrainComponent* Brain = Controller ? Controller->GetBrainComponent() : nullptr;
	if (!Brain) return;
	if (bPaused) Brain->PauseLogic(TEXT("Waiting for Gym action"));
	else Brain->ResumeLogic(TEXT("Gym action received or episode ended"));
	Runtime.bBrainPaused = bPaused;
}

void ADSimSimulationManager::SetPairDecisionPaused(int32 PairIndex, bool bPaused)
{
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex) ||
		!PairConfigs[PairIndex].bGymControlled) return;
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
	const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
	if (Runtime.bDecisionPaused == bPaused || (bPaused && !Runtime.bEpisodeRunning)) return;
	if (bPaused)
	{
		Runtime.PauseBeganAt = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0f;
		if (IsValid(Config.Bot))
		{
			Runtime.BotTimeDilation = Config.Bot->CustomTimeDilation;
			Config.Bot->CustomTimeDilation = 0.0f;
		}
		if (IsValid(Config.Drone))
		{
			Runtime.DroneTimeDilation = Config.Drone->CustomTimeDilation;
			Config.Drone->CustomTimeDilation = 0.0f;
		}
		GetWorldTimerManager().PauseTimer(Runtime.TimeoutTimerHandle);
	}
	else
	{
		if (IsValid(Config.Bot)) Config.Bot->CustomTimeDilation = Runtime.BotTimeDilation;
		if (IsValid(Config.Drone)) Config.Drone->CustomTimeDilation = Runtime.DroneTimeDilation;
		GetWorldTimerManager().UnPauseTimer(Runtime.TimeoutTimerHandle);
		if (GetWorld()) Runtime.PausedWorldSeconds += GetWorld()->GetTimeSeconds() - Runtime.PauseBeganAt;
	}
	Runtime.bDecisionPaused = bPaused;
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimGymPauseTrace")))
	{
		const double WorldNow = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
		UE_LOG(LogTemp, Display, TEXT("[GymTimingLedger] event=%s run=%d pair=%d episode=%d frame=%llu world=%.9f start=%.9f paused_total=%.9f timer_elapsed=%.9f timer_remaining=%.9f active_world=%.9f"),
			bPaused ? TEXT("pause") : TEXT("resume"), RunId, PairIndex, Runtime.CurrentEpisodeId,
			static_cast<unsigned long long>(GFrameCounter), WorldNow, Runtime.EpisodeStartedAt,
			Runtime.PausedWorldSeconds, GetWorldTimerManager().GetTimerElapsed(Runtime.TimeoutTimerHandle),
			GetWorldTimerManager().GetTimerRemaining(Runtime.TimeoutTimerHandle),
			WorldNow - Runtime.EpisodeStartedAt - Runtime.PausedWorldSeconds);
		const FVector BotLocation = IsValid(Config.Bot) ? Config.Bot->GetActorLocation() : FVector::ZeroVector;
		const FVector BotVelocity = IsValid(Config.Bot) ? Config.Bot->GetVelocity() : FVector::ZeroVector;
		const FVector DroneLocation = IsValid(Config.Drone) ? Config.Drone->GetActorLocation() : FVector::ZeroVector;
		const FVector DroneVelocity = IsValid(Config.Drone) ? Config.Drone->GetVelocity() : FVector::ZeroVector;
		Runtime.GymTimingLedgerRows += FString::Printf(TEXT("%s,%d,%d,%d,%llu,%.9f,%.9f,%.9f,%.9f,%.9f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n"),
			bPaused ? TEXT("pause") : TEXT("resume"), RunId, PairIndex, Runtime.CurrentEpisodeId,
			static_cast<unsigned long long>(GFrameCounter), WorldNow,
			GetWorldTimerManager().GetTimerElapsed(Runtime.TimeoutTimerHandle),
			GetWorldTimerManager().GetTimerRemaining(Runtime.TimeoutTimerHandle),
			Runtime.PausedWorldSeconds, WorldNow - Runtime.EpisodeStartedAt - Runtime.PausedWorldSeconds,
			BotLocation.X, BotLocation.Y, BotLocation.Z, BotVelocity.X, BotVelocity.Y, BotVelocity.Z,
			DroneLocation.X, DroneLocation.Y, DroneLocation.Z, DroneVelocity.X, DroneVelocity.Y, DroneVelocity.Z);
	}
}

void ADSimSimulationManager::SchedulePPOPhysicalTerminalProbe(int32 PairIndex)
{
	FString Mode;
	if (!FParse::Value(FCommandLine::Get(), TEXT("DSimPPOPhysicalTerminalProbe="), Mode)) return;
	if ((Mode != TEXT("Crash") && Mode != TEXT("Passive")) || PairIndex != 0 || !PairConfigs.IsValidIndex(PairIndex) ||
		!PairConfigs[PairIndex].bGymControlled || PairConfigs[PairIndex].EpisodesCount > 2 || RequestedFixedSimulationFPS != 60 ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimDronePhysicalCollision")) ||
		!FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2")))
		UE_LOG(LogTemp, Fatal, TEXT("[PPOPhysicalProbe] Requires pair-zero fixed-60 Gym physical AttackDiveV2"));
	bPPOProbeSawDive = false;
	bPPOProbeApproaching = false;
	PPOProbeApproachSteps = 0;
	FTimerHandle Handle;
	FTimerDelegate Delegate;
	Delegate.BindUObject(this, &ADSimSimulationManager::HandlePPOPhysicalTerminalProbe, PairIndex);
	GetWorldTimerManager().SetTimer(Handle, Delegate, 0.2f, false);
}

void ADSimSimulationManager::HandlePPOPhysicalTerminalProbe(int32 PairIndex)
{
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex) ||
		!PairRuntimes[PairIndex].bEpisodeRunning || PairRuntimes[PairIndex].CurrentEpisodeId != 1) return;
	if (PairRuntimes[PairIndex].bDecisionPaused)
	{
		FTimerHandle Handle;
		FTimerDelegate Delegate;
		Delegate.BindUObject(this, &ADSimSimulationManager::HandlePPOPhysicalTerminalProbe, PairIndex);
		GetWorldTimerManager().SetTimer(Handle, Delegate, 0.05f, false);
		return;
	}
	ADSimDronePawn* Drone = PairConfigs[PairIndex].Drone;
	ADSimCharacter* Bot = PairConfigs[PairIndex].Bot;
	UBoxComponent* Root = IsValid(Drone) ? Cast<UBoxComponent>(Drone->GetRootComponent()) : nullptr;
	if (!Root || !IsValid(Bot)) UE_LOG(LogTemp, Fatal, TEXT("[PPOPhysicalProbe] Missing physical drone or bot"));
	FString Mode;
	FParse::Value(FCommandLine::Get(), TEXT("DSimPPOPhysicalTerminalProbe="), Mode);
	if (Mode == TEXT("Passive"))
	{
		if (!bPPOProbeApproaching)
		{
			if (Drone->IsAttackDiveActive()) bPPOProbeSawDive = true;
			if (!bPPOProbeSawDive || Drone->IsAttackDiveActive())
			{
				FTimerHandle Handle;
				FTimerDelegate Delegate;
				Delegate.BindUObject(this, &ADSimSimulationManager::HandlePPOPhysicalTerminalProbe, PairIndex);
				GetWorldTimerManager().SetTimer(Handle, Delegate, 0.05f, false);
				return;
			}
			Drone->StopAutopilotLogic();
			const FVector BotLocation = Bot->GetActorLocation();
			const FVector Candidates[] = { FVector(120,0,0), FVector(-120,0,0), FVector(0,120,0), FVector(0,-120,0) };
			FVector Offset = FVector::ZeroVector;
			for (const FVector& Candidate : Candidates)
			{
				const FVector StartCandidate = BotLocation + Candidate;
				FCollisionQueryParams SightParams;
				SightParams.AddIgnoredActor(Drone);
				SightParams.AddIgnoredActor(Bot);
				if (!GetWorld()->OverlapBlockingTestByChannel(StartCandidate, Drone->GetActorQuat(), ECC_WorldStatic,
					FCollisionShape::MakeBox(Root->GetScaledBoxExtent())) &&
					!GetWorld()->LineTraceTestByChannel(StartCandidate, BotLocation, ECC_Visibility, SightParams))
				{ Offset = Candidate; break; }
			}
			if (Offset.IsNearlyZero() || !Drone->SetActorLocation(BotLocation + Offset, false, nullptr, ETeleportType::TeleportPhysics))
				UE_LOG(LogTemp, Fatal, TEXT("[PPOPhysicalProbe] No clear physical post-dive approach"));
			bPPOProbeApproaching = true;
			UE_LOG(LogTemp, Display, TEXT("[PPOPhysicalProbe] mode=Passive phase=approach_start pair=%d episode=%d attack_active=%d bot_distance=%.3f"),
				PairIndex, PairRuntimes[PairIndex].CurrentEpisodeId, Drone->IsAttackDiveActive() ? 1 : 0,
				FVector::Dist(Drone->GetActorLocation(), Bot->GetActorLocation()));
			FTimerHandle Handle;
			FTimerDelegate Delegate;
			Delegate.BindUObject(this, &ADSimSimulationManager::HandlePPOPhysicalTerminalProbe, PairIndex);
			GetWorldTimerManager().SetTimer(Handle, Delegate, 1.f / 60.f, false);
			return;
		}
		if (++PPOProbeApproachSteps > 30)
		{
			UE_LOG(LogTemp, Error, TEXT("[PPOPhysicalProbe] Passive contact did not occur within 30 physical steps"));
			return;
		}
		const FVector ToBot = Bot->GetActorLocation() - Drone->GetActorLocation();
		const FVector Requested = ToBot.GetClampedToMaxSize(30.f);
		FHitResult Hit;
		Drone->AddActorWorldOffset(Requested, true, &Hit);
		UE_LOG(LogTemp, Display, TEXT("[PPOPhysicalProbe] mode=Passive phase=step pair=%d episode=%d step=%d saw_dive=1 attack_active=%d bot_distance=%.3f requested=%s overlapping=%d terminal=%d"),
			PairIndex, PairRuntimes[PairIndex].CurrentEpisodeId, PPOProbeApproachSteps, Drone->IsAttackDiveActive() ? 1 : 0,
			FVector::Dist(Drone->GetActorLocation(), Bot->GetActorLocation()), *Requested.ToString(), Root->IsOverlappingActor(Bot) ? 1 : 0,
			PairRuntimes[PairIndex].bEpisodeRunning ? 0 : 1);
		if (PairRuntimes[PairIndex].bEpisodeRunning)
		{
			FTimerHandle Handle;
			FTimerDelegate Delegate;
			Delegate.BindUObject(this, &ADSimSimulationManager::HandlePPOPhysicalTerminalProbe, PairIndex);
			GetWorldTimerManager().SetTimer(Handle, Delegate, 1.f / 60.f, false);
		}
		return;
	}
	Drone->StopAutopilotLogic();
	const FVector Start = Drone->GetActorLocation() + FVector(0, 0, 3000);
	if (FVector::Dist(Start, Bot->GetActorLocation()) < 1000.f ||
		GetWorld()->OverlapBlockingTestByChannel(Start, Drone->GetActorQuat(), ECC_WorldStatic,
		FCollisionShape::MakeBox(Root->GetScaledBoxExtent())) ||
		!Drone->SetActorLocation(Start, false, nullptr, ETeleportType::TeleportPhysics))
		UE_LOG(LogTemp, Fatal, TEXT("[PPOPhysicalProbe] Unsafe isolated drone placement"));
	FActorSpawnParameters Spawn;
	Spawn.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AActor* Wall = GetWorld()->SpawnActor<AActor>(Start + FVector(500, 0, 0), FRotator::ZeroRotator, Spawn);
	if (!Wall) UE_LOG(LogTemp, Fatal, TEXT("[PPOPhysicalProbe] Could not spawn environment wall"));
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
	UE_LOG(LogTemp, Display, TEXT("[PPOPhysicalProbe] mode=Crash pair=%d episode=%d bot_distance=%.3f requested=%s applied=%s blocking=%d actor=%s terminal=%d"),
		PairIndex, PairRuntimes[PairIndex].CurrentEpisodeId, FVector::Dist(Drone->GetActorLocation(), Bot->GetActorLocation()),
		*Requested.ToString(), *(Drone->GetActorLocation() - Start).ToString(), Hit.bBlockingHit ? 1 : 0,
		*GetNameSafe(Hit.GetActor()), PairRuntimes[PairIndex].bEpisodeRunning ? 0 : 1);
	if (!Hit.bBlockingHit || Hit.GetActor() != Wall)
		UE_LOG(LogTemp, Error, TEXT("[PPOPhysicalProbe] Expected genuine wall blocking hit"));
	Wall->Destroy();
}

void ADSimSimulationManager::NotifyBotReachedGoal(AActor* BotActor)
{
	const int32 PairIndex = FindPairIndexByBot(BotActor);
	FinishEpisodeForPair(PairIndex, EDSimEpisodeFinishReason::GoalReached);
}

void ADSimSimulationManager::NotifyBotKilled(AActor* BotActor)
{
	const int32 PairIndex = FindPairIndexByBot(BotActor);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2")))
		UE_LOG(LogTemp, Display, TEXT("[DroneTerminalNotify] reason=BotKilledByDrone pair=%d episode=%d running=%d actor=%s"),
			PairIndex, PairRuntimes.IsValidIndex(PairIndex) ? PairRuntimes[PairIndex].CurrentEpisodeId : -1,
			PairRuntimes.IsValidIndex(PairIndex) && PairRuntimes[PairIndex].bEpisodeRunning ? 1 : 0, *GetNameSafe(BotActor));
	FinishEpisodeForPair(PairIndex, EDSimEpisodeFinishReason::BotKilledByDrone);
}

void ADSimSimulationManager::NotifyDroneCrashed(AActor* DroneActor)
{
	const int32 PairIndex = FindPairIndexByDrone(DroneActor);
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimAttackDiveV2")))
		UE_LOG(LogTemp, Display, TEXT("[DroneTerminalNotify] reason=DroneCrashed pair=%d episode=%d running=%d actor=%s"),
			PairIndex, PairRuntimes.IsValidIndex(PairIndex) ? PairRuntimes[PairIndex].CurrentEpisodeId : -1,
			PairRuntimes.IsValidIndex(PairIndex) && PairRuntimes[PairIndex].bEpisodeRunning ? 1 : 0, *GetNameSafe(DroneActor));
	FinishEpisodeForPair(PairIndex, EDSimEpisodeFinishReason::DroneCrashed);
}

void ADSimSimulationManager::BuildRuntimes()
{
	PairRuntimes.SetNum(PairConfigs.Num());

	for (FDSimExperimentPairRuntime& Runtime : PairRuntimes)
	{
		Runtime.bEpisodeRunning = false;
		Runtime.bPairFinished = false;
		Runtime.CompletedEpisodes = 0;
		Runtime.CurrentEpisodeId = 0;
		Runtime.ActiveAlgorithm = nullptr;
		// Keep the transport/backend alive if a new Run starts in the same process.
	}
}

void ADSimSimulationManager::SaveInitialSnapshots()
{
	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex))
		{
			continue;
		}

		const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
		FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];

		if (!Config.bEnabled)
		{
			continue;
		}

		SaveSnapshot(Runtime.DroneSnapshot, Config.Drone);
		SaveSnapshot(Runtime.BotSnapshot, Config.Bot);
		if (IsValid(Config.Bot))
		{
			TArray<AActor*> Goals;
			UGameplayStatics::GetAllActorsOfClassWithTag(this, ADSimGoalActor::StaticClass(),
				Config.Bot->BotEnvironmentTag, Goals);
			if (!Goals.IsEmpty()) SaveSnapshot(Runtime.GoalSnapshot, Goals[0]);
		}
	}
}

void ADSimSimulationManager::ApplyScenarioDifficulty(int32 PairIndex)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_ApplyScenarioDifficulty);
	if (ScenarioDifficulty.IsEmpty() || !ScenarioDifficultyPairs.Contains(PairIndex)) return;
	check(PairConfigs.IsValidIndex(PairIndex) && PairRuntimes.IsValidIndex(PairIndex));
	const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
	const FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
	if (!IsValid(Config.Bot) || !IsValid(Config.Drone) || !IsValid(Runtime.GoalSnapshot.Actor))
	{
		UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] Missing bot, drone, or goal for pair %d"), PairIndex);
		return;
	}
	ADSimCharacterAIController* Controller = Cast<ADSimCharacterAIController>(Config.Bot->GetController());
	if (!IsValid(Controller) || !IsValid(Controller->GetBlackboardComponent()))
	{
		UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] Missing bot controller or blackboard for pair %d"), PairIndex);
		return;
	}
	const auto UpdateGoal = [Controller](const FVector& Location)
	{
		Controller->GetBlackboardComponent()->SetValueAsVector(AIBlackboardKeys::GoalLocation, Location);
		if (IsValid(Controller->RLComp)) Controller->RLComp->SetGoalPosition(Location);
	};
	// Keep the blackboard consistent with the restored goal if a candidate is rejected.
	UpdateGoal(Runtime.GoalSnapshot.InitialTransform.GetLocation());
	FVector DroneOffset = FVector::ZeroVector;
	FVector GoalOffset = FVector::ZeroVector;
	if (ScenarioDifficulty.Equals(TEXT("Medium"), ESearchCase::IgnoreCase))
	{
		DroneOffset = FVector(1000.0, 0.0, 0.0);
		GoalOffset = FVector(0.0, (Runtime.EpisodeScenarioSeed & 1) ? 1200.0 : -1200.0, 0.0);
	}
	else if (ScenarioDifficulty.Equals(TEXT("CoverTest"), ESearchCase::IgnoreCase))
	{
		// Place the pursuer beyond the existing south cover lane; keep the map asset untouched.
		DroneOffset = FVector(2800.0, -2600.0, 0.0);
		GoalOffset = FVector(0.0, (Runtime.EpisodeScenarioSeed % 5 - 2) * 400.0, 0.0);
	}
	else if (ScenarioDifficulty.Equals(TEXT("Hard"), ESearchCase::IgnoreCase))
	{
		DroneOffset = FVector(3500.0, 0.0, 0.0);
		GoalOffset = FVector(0.0, (Runtime.EpisodeScenarioSeed & 1) ? 2200.0 : -2200.0, 0.0);
	}
	if (bScenarioDroneOffsetOverride) DroneOffset.X = ScenarioDroneOffsetX;
	const FVector BotLocation = Config.Bot->GetActorLocation();
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimIntermediateThreat")))
	{
		if (!ScenarioDifficulty.Equals(TEXT("Medium"), ESearchCase::IgnoreCase) ||
			FParse::Param(FCommandLine::Get(), TEXT("DSimGoalOnlyValidation")) || BenchmarkArenaCount != 1)
			UE_LOG(LogTemp, Fatal, TEXT("[IntermediateThreat] Requires one Medium arena and an active drone"));
		// The first 3800/5200 cm diagnostic had an untrained success ceiling;
		// keep a short route and use a longer interception route without changing rewards.
		const float GoalDistance = (Runtime.EpisodeScenarioSeed & 1) ? 7000.0f : 3800.0f;
		GoalOffset = FVector(BotLocation.X + GoalDistance, BotLocation.Y,
			Runtime.GoalSnapshot.InitialTransform.GetLocation().Z) - Runtime.GoalSnapshot.InitialTransform.GetLocation();
		DroneOffset = FVector(-1500.0f, 0.0f, 0.0f);
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimGoalOnlyValidation")))
	{
		FString ScriptedGoalOnlyPolicy;
		const bool bScriptedFixedGoalOnly = !FixedActionBudgets.IsEmpty() &&
			FParse::Value(FCommandLine::Get(), TEXT("DSimScriptedPolicy="), ScriptedGoalOnlyPolicy) &&
			ScriptedGoalOnlyPolicy.Equals(TEXT("TowardGoal"), ESearchCase::IgnoreCase);
		if (PairIndex != 0 && !bSharedQLearner && !bScriptedFixedGoalOnly)
			UE_LOG(LogTemp, Fatal, TEXT("Multi-pair GoalOnly requires shared Q or fixed-action scripted control"));
		// A separate control scenario: same geometry/reward, nearby goal, no drone threat.
		GoalOffset=FVector(BotLocation.X+1500.0, BotLocation.Y, Runtime.GoalSnapshot.InitialTransform.GetLocation().Z)-Runtime.GoalSnapshot.InitialTransform.GetLocation();
	}
	const FVector GoalLocation = Runtime.GoalSnapshot.InitialTransform.GetLocation() + GoalOffset;
	const FVector DroneLocation = Runtime.DroneSnapshot.InitialTransform.GetLocation() + DroneOffset;
	if (FVector::Dist2D(DroneLocation, BotLocation) < 500.0f)
	{
		UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] Rejected drone spawn too close to bot"));
		return;
	}
	bool bValidGoal = true;
	if (!GoalOffset.IsNearlyZero())
	{
		UNavigationSystemV1* Nav = UNavigationSystemV1::GetCurrent(GetWorld());
		FNavLocation BotNav, GoalNav;
		bValidGoal = Nav && Nav->ProjectPointToNavigation(BotLocation, BotNav, FVector(300, 300, 500)) &&
			Nav->ProjectPointToNavigation(GoalLocation, GoalNav, FVector(300, 300, 500));
		if (bValidGoal)
		{
			UNavigationPath* Path = UNavigationSystemV1::FindPathToLocationSynchronously(GetWorld(), BotNav.Location, GoalNav.Location);
			bValidGoal = Path && Path->IsValid() && !Path->IsPartial();
		}
	}
	if (!bValidGoal)
	{
		UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] Rejected unreachable goal %s for pair %d episode %d"),
			*GoalLocation.ToString(), PairIndex, Runtime.CurrentEpisodeId);
		return;
	}
	if (ScenarioDifficulty.Equals(TEXT("CoverTest"), ESearchCase::IgnoreCase) ||
		FParse::Param(FCommandLine::Get(), TEXT("DSimIntermediateThreat")))
	{
		UNavigationSystemV1* Nav = UNavigationSystemV1::GetCurrent(GetWorld());
		FNavLocation BotNav;
		bool bReachableCover = false;
		TArray<AActor*> Covers;
		UGameplayStatics::GetAllActorsOfClass(this, ADSimCoverActor::StaticClass(), Covers);
		if (Nav && Nav->ProjectPointToNavigation(BotLocation, BotNav, FVector(300, 300, 500)))
		{
			for (const AActor* Cover : Covers)
			{
				if (!IsValid(Cover) || FVector::Dist2D(BotLocation, Cover->GetActorLocation()) > 3000.0f) continue;
				FNavLocation CoverNav;
				if (!Nav->ProjectPointToNavigation(Cover->GetActorLocation(), CoverNav, FVector(300, 300, 500))) continue;
				UNavigationPath* Path = UNavigationSystemV1::FindPathToLocationSynchronously(GetWorld(), BotNav.Location, CoverNav.Location);
				if (Path && Path->IsValid() && !Path->IsPartial()) { bReachableCover = true; break; }
			}
		}
		if (!bReachableCover)
			UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] No nearby reachable cover for pair %d episode %d"),
				PairIndex, Runtime.CurrentEpisodeId);
	}
	if (!Runtime.GoalSnapshot.Actor->SetActorLocation(GoalLocation, false, nullptr, ETeleportType::TeleportPhysics))
		UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] Failed to place goal for pair %d"), PairIndex);
	UpdateGoal(GoalLocation);
	if (!Config.Drone->SetActorLocation(DroneLocation, false, nullptr, ETeleportType::TeleportPhysics))
		UE_LOG(LogTemp, Fatal, TEXT("[ScenarioDifficulty] Failed to place drone for pair %d"), PairIndex);
	UE_LOG(LogTemp, Display, TEXT("[ScenarioDifficulty] run=%d pair=%d episode=%d profile=%s seed=%d bot=%s drone=%s goal=%s mode=%d"),
		RunId, PairIndex, Runtime.CurrentEpisodeId, *ScenarioDifficulty, Runtime.EpisodeScenarioSeed,
		*BotLocation.ToString(), *Config.Drone->GetActorLocation().ToString(), *GoalLocation.ToString(),
		static_cast<int32>(Config.DroneMode));
}

void ADSimSimulationManager::SaveSnapshot(FDSimActorSnapshot& Snapshot, AActor* Actor) const
{
	if (!IsValid(Actor))
	{
		return;
	}

	Snapshot.Actor = Actor;
	Snapshot.InitialTransform = Actor->GetActorTransform();
}

void ADSimSimulationManager::ResetActorFromSnapshot(const FDSimActorSnapshot& Snapshot) const
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_ResetActorFromSnapshot);
	if (!IsValid(Snapshot.Actor))
	{
		return;
	}

	Snapshot.Actor->SetActorTransform(
		Snapshot.InitialTransform,
		false,
		nullptr,
		ETeleportType::TeleportPhysics
	);

	if (UPrimitiveComponent* RootPrimitive = Cast<UPrimitiveComponent>(Snapshot.Actor->GetRootComponent()))
	{
		RootPrimitive->SetPhysicsLinearVelocity(FVector::ZeroVector);
		RootPrimitive->SetPhysicsAngularVelocityInDegrees(FVector::ZeroVector);
	}

	if (UMovementComponent* MovementComponent = Snapshot.Actor->FindComponentByClass<UMovementComponent>())
	{
		MovementComponent->StopMovementImmediately();
	}
}

UDSimBotTrainingAlgorithmComponent* ADSimSimulationManager::EnsureAlgorithmForPair(int32 PairIndex)
{
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex))
	{
		return nullptr;
	}

	FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];

	if (!IsValid(Config.Bot))
	{
		return nullptr;
	}

	UDSimBotTrainingAlgorithmComponent* Existing =
		Config.Bot->FindComponentByClass<UDSimBotTrainingAlgorithmComponent>();

	UE_LOG(LogTemp, Warning,
	       TEXT("[SimManager] EnsureAlgorithmForPair Pair=%d Bot=%s AlgorithmClass=%s Existing=%s"),
	       PairIndex,
	       *GetNameSafe(Config.Bot),
	       *GetNameSafe(Config.AlgorithmClass),
	       *GetNameSafe(Existing)
	);

	if (IsValid(Existing))
	{
		if (!Config.AlgorithmClass || Existing->GetClass() == Config.AlgorithmClass)
		{
			Runtime.ActiveAlgorithm = Existing;
			return Existing;
		}

		Existing->DestroyComponent();
	}

	if (!Config.AlgorithmClass)
	{
		return nullptr;
	}

	UDSimBotTrainingAlgorithmComponent* NewAlgorithm =
		NewObject<UDSimBotTrainingAlgorithmComponent>(Config.Bot, Config.AlgorithmClass);

	if (!IsValid(NewAlgorithm))
	{
		return nullptr;
	}

	NewAlgorithm->RegisterComponent();
	Runtime.ActiveAlgorithm = NewAlgorithm;

	return NewAlgorithm;
}

void ADSimSimulationManager::ConfigureDroneForPair(int32 PairIndex)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_ConfigureDroneForPair);
	if (!PairConfigs.IsValidIndex(PairIndex))
	{
		return;
	}

	const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];

	if (!IsValid(Config.Drone) || !IsValid(Config.Bot))
	{
		return;
	}

	Config.Drone->StopAutopilotLogic();
	Config.Drone->ResetAutopilotRuntime();
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimGoalOnlyValidation")))
	{
		Config.Drone->SetActorEnableCollision(false);
		Config.Drone->SetActorHiddenInGame(true);
		Config.Drone->SetActorTickEnabled(false);
		if (auto* Root=Cast<UPrimitiveComponent>(Config.Drone->GetRootComponent())) Root->SetSimulatePhysics(false);
		TArray<UActorComponent*> Components; Config.Drone->GetComponents(Components);
		for (auto* Component:Components) Component->SetComponentTickEnabled(false);
		if (auto* Controller=Cast<ADSimCharacterAIController>(Config.Bot->GetController()))
			if (Controller->GetBlackboardComponent()) Controller->GetBlackboardComponent()->ClearValue(AIBlackboardKeys::DroneActor);
		UE_LOG(LogTemp,Display,TEXT("[GoalOnlyValidation] pair=%d threat_disabled=1 goal_offset_cm=1500 reward_unchanged=1"),PairIndex);
		return;
	}

	Config.Drone->SetArenaId(Config.ArenaId);
	Config.Drone->SetTargetBot(Config.Bot);
	Config.Drone->SetDroneControlMode(Config.DroneMode);
	if (bUseScenarioSeed && PairRuntimes.IsValidIndex(PairIndex))
		Config.Drone->SetScenarioSeed(PairRuntimes[PairIndex].EpisodeScenarioSeed ^ 0x5A17C3);
	else Config.Drone->ClearScenarioSeed();

	if (UDSimDroneTelemetryComponent* Telemetry =
		Config.Drone->FindComponentByClass<UDSimDroneTelemetryComponent>())
	{
		const int32 EpisodeId = PairRuntimes.IsValidIndex(PairIndex)
			                        ? PairRuntimes[PairIndex].CurrentEpisodeId
			                        : 0;

		Telemetry->ClearFrames();
		Telemetry->SetEpisodeId(EpisodeId);
	}

	Config.Drone->StartAutopilotLogic();
}

void ADSimSimulationManager::ConfigureAlgorithmForPair(int32 PairIndex)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_ConfigureAlgorithmForPair);
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex))
	{
		return;
	}

	FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];

	if (!Runtime.ActiveAlgorithm)
	{
		return;
	}

	FDSimAlgorithmRuntimeContext Context;
	Context.ArenaId = Config.ArenaId;
	Context.RunId = RunId;
	Context.StateRepresentationMode = Config.StateRepresentationMode;

	Context.InitialTrainingFile = Config.bLoadInitialTrainingFileOnExperimentStart
		                              ? Config.InitialTrainingFile
		                              : TEXT("");

	Context.OutputDirectory = BuildPairDirectory(Config);
	Context.OutputTrainingFile = BuildTrainingDataFileName(Config, 0);

	Runtime.ActiveAlgorithm->InitializeAlgorithm(Context, Config.AlgorithmConfig);
	if (Config.AlgorithmConfig)
	{
		FString EffectiveConfig;
		FJsonObjectConverter::UStructToJsonObjectString(Config.AlgorithmConfig->GetClass(),
			Config.AlgorithmConfig, EffectiveConfig, 0, 0, 0, nullptr, false);
		UE_LOG(LogTemp, Display, TEXT("[EffectiveTrainingConfig] pair=%d algorithm=%s timeout=%.3f initial_table=%s parameters=%s"),
			PairIndex, *Runtime.ActiveAlgorithm->GetClass()->GetName(), Config.EpisodeTimeoutSeconds,
			*Context.InitialTrainingFile, *EffectiveConfig);
	}
	if (bSeedTrainingRng)
	{
		const int32 BaseSeed = bScenarioSeedOverride ? ScenarioSeedBase : Config.RandomSeed;
		Runtime.ActiveAlgorithm->SetTrainingRandomSeed(BaseSeed ^ (0x4D595DF4 + PairIndex * 131));
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimEvaluationOnly")) &&
		!Runtime.ActiveAlgorithm->LoadTrainingData(Context.InitialTrainingFile))
	{
		UE_LOG(LogTemp, Fatal, TEXT("[Evaluation] Failed to load Q table: %s"), *Context.InitialTrainingFile);
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimEvaluationOnly")))
		UE_LOG(LogTemp, Display, TEXT("[Evaluation] Loaded Q table: %s"), *Context.InitialTrainingFile);
	FString ScriptedPolicy;
	FParse::Value(FCommandLine::Get(), TEXT("DSimScriptedPolicy="), ScriptedPolicy);
	Runtime.ActiveAlgorithm->SetEvaluationOnly(FParse::Param(FCommandLine::Get(), TEXT("DSimEvaluationOnly")) || !ScriptedPolicy.IsEmpty());
}

void ADSimSimulationManager::HandleEpisodeTimeout(int32 PairIndex)
{
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimFixedTimeoutProbe")) && PairRuntimes.IsValidIndex(PairIndex))
		UE_LOG(LogTemp, Display, TEXT("[TimeoutProbe] phase=fired pair=%d episode=%d world=%.9f manager_start=%.9f fixed_steps=%lld"),
			PairIndex, PairRuntimes[PairIndex].CurrentEpisodeId, GetWorld()->GetTimeSeconds(),
			PairRuntimes[PairIndex].EpisodeStartedAt, FixedWorldSteps);
	FinishEpisodeForPair(PairIndex, EDSimEpisodeFinishReason::Timeout);
}

void ADSimSimulationManager::ScheduleNextEpisodeForPair(int32 PairIndex)
{
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex))
	{
		return;
	}

	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
	const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];

	FTimerDelegate NextEpisodeDelegate;
	NextEpisodeDelegate.BindUObject(this, &ADSimSimulationManager::StartEpisodeForPair, PairIndex);

	GetWorldTimerManager().SetTimer(
		Runtime.NextEpisodeTimerHandle,
		NextEpisodeDelegate,
		bQuantizeFixedTimers ? FMath::Max(0.0f, Config.DelayBeforeNextEpisode - 0.0001f) : Config.DelayBeforeNextEpisode,
		false
	);
}

void ADSimSimulationManager::SavePairOutputs(int32 PairIndex, EDSimEpisodeFinishReason FinishReason)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_SavePairOutputs);
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex))
	{
		UE_LOG(LogTemp, Error, TEXT("[SimManager] SavePairOutputs failed: invalid PairIndex=%d"), PairIndex);
		return;
	}

	const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
	FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];

	UE_LOG(LogTemp, Warning,
	       TEXT("[SimManager] SavePairOutputs Pair=%d Episode=%d OutputName=%s"),
	       PairIndex,
	       Runtime.CurrentEpisodeId,
	       *Config.OutputName
	);

	if (IsValid(Config.Drone))
	{
		if (UDSimDroneTelemetryComponent* Telemetry =
			Config.Drone->FindComponentByClass<UDSimDroneTelemetryComponent>())
		{
			const FString TelemetryFile = BuildTelemetryFileName(Config, Runtime.CurrentEpisodeId);

			const bool bTelemetrySaved = Telemetry->SaveTelemetryToCsv(TelemetryFile);
			if (!bTelemetrySaved) RecordPerformanceError(PairIndex, TEXT("TelemetrySave"), TelemetryFile);

			UE_LOG(LogTemp, Warning,
			       TEXT("[SimManager] Telemetry save: %s | Path=%s"),
			       bTelemetrySaved ? TEXT("OK") : TEXT("FAILED"),
			       *TelemetryFile
			);
		}
		else RecordPerformanceError(PairIndex, TEXT("TelemetryMissing"), GetNameSafe(Config.Drone));
	}
	else RecordPerformanceError(PairIndex, TEXT("DroneMissing"), FString::Printf(TEXT("episode=%d"), Runtime.CurrentEpisodeId));

	if (Config.bSaveTrainingDataAfterEachEpisode && IsValid(Runtime.ActiveAlgorithm))
	{
		const FString TrainingFile = BuildTrainingDataFileName(Config, Runtime.CurrentEpisodeId);
		const bool bTrainingSaved = Runtime.ActiveAlgorithm->SaveTrainingData(TrainingFile);
		if (!bTrainingSaved) RecordPerformanceError(PairIndex, TEXT("QTableSave"), TrainingFile);
	}
	else if (Config.bSaveTrainingDataAfterEachEpisode && !Config.PolicyBackendClass)
	{
		RecordPerformanceError(PairIndex, TEXT("QTableSave"), TEXT("ActiveAlgorithm is null"));
	}
	AppendEpisodeSummary(PairIndex, FinishReason);
	if (!FullCheckpointIdentity.IsEmpty() && IsValid(Runtime.ActiveAlgorithm) &&
		FinishReason != EDSimEpisodeFinishReason::StoppedManually && FinishReason != EDSimEpisodeFinishReason::ExternalPolicyError &&
		Runtime.bEpisodeSaveSucceeded && Runtime.EpisodeErrorCount == 0)
	{
		const FString Checkpoint = BuildPairDirectory(Config) / FString::Printf(TEXT("checkpoint_ep_%03d.json"), Runtime.CurrentEpisodeId);
		if (!Runtime.ActiveAlgorithm->SaveFullCheckpoint(Checkpoint, FullCheckpointIdentity))
		{
			RecordPerformanceError(PairIndex, TEXT("CheckpointSave"), Checkpoint);
			UE_LOG(LogTemp, Fatal, TEXT("[Checkpoint] Save failed; refusing further training"));
		}
	}

	if (!Config.bSaveTrainingDataAfterEachEpisode)
	{
		UE_LOG(LogTemp, Warning,
		       TEXT("[SimManager] Training data save skipped: bSaveTrainingDataAfterEachEpisode=false"));
		return;
	}

	if (!IsValid(Runtime.ActiveAlgorithm))
	{
		if (!Config.PolicyBackendClass)
			UE_LOG(LogTemp, Error, TEXT("[SimManager] Training data save failed: ActiveAlgorithm is null"));
		return;
	}

	// Q state is saved before the summary so SaveSucceeded reflects the outcome.
}

int32 ADSimSimulationManager::FindPairIndexByBot(AActor* BotActor) const
{
	for (int32 i = 0; i < PairConfigs.Num(); ++i)
	{
		if (PairConfigs[i].Bot == BotActor)
		{
			return i;
		}
	}

	return INDEX_NONE;
}

int32 ADSimSimulationManager::FindPairIndexByDrone(AActor* DroneActor) const
{
	for (int32 i = 0; i < PairConfigs.Num(); ++i)
	{
		if (PairConfigs[i].Drone == DroneActor)
		{
			return i;
		}
	}

	return INDEX_NONE;
}

bool ADSimSimulationManager::AreAllPairsFinished() const
{
	for (int32 i = 0; i < PairConfigs.Num(); ++i)
	{
		if (!PairConfigs[i].bEnabled)
		{
			continue;
		}

		if (!PairRuntimes.IsValidIndex(i) || !PairRuntimes[i].bPairFinished)
		{
			return false;
		}
	}

	return true;
}

FString ADSimSimulationManager::BuildRunDirectory() const
{
	const FString Path = FPaths::ProjectSavedDir() / TEXT("Experiments") /
		FString::Printf(TEXT("Run_%03d"), RunId);

	return FPaths::ConvertRelativePathToFull(Path);
}

FString ADSimSimulationManager::BuildPairDirectory(const FDSimExperimentPairConfig& Config) const
{
	const FString Path = BuildRunDirectory() /
		FString::Printf(TEXT("Arena_%02d_%s"), Config.ArenaId, *Config.OutputName);

	return FPaths::ConvertRelativePathToFull(Path);
}

FString ADSimSimulationManager::BuildTrainingDataFileName(
	const FDSimExperimentPairConfig& Config,
	int32 EpisodeId
) const
{
	const FString Directory = BuildPairDirectory(Config);
	IFileManager::Get().MakeDirectory(*Directory, true);

	const FString FileName = EpisodeId <= 0
		                         ? TEXT("training_final.json")
		                         : FString::Printf(TEXT("training_ep_%03d.json"), EpisodeId);

	return FPaths::ConvertRelativePathToFull(Directory / FileName);
}

FString ADSimSimulationManager::BuildTelemetryFileName(
	const FDSimExperimentPairConfig& Config,
	int32 EpisodeId
) const
{
	const FString Directory = BuildPairDirectory(Config);
	IFileManager::Get().MakeDirectory(*Directory, true);

	return FPaths::ConvertRelativePathToFull(
		Directory / FString::Printf(TEXT("telemetry_ep_%03d.csv"), EpisodeId)
	);
}

void ADSimSimulationManager::DrawDebugInfo() const
{
	if (!GEngine)
	{
		return;
	}

	int32 RunningPairs = 0;
	int32 FinishedPairs = 0;
	int32 CompletedEpisodes = 0;
	int32 TargetEpisodes = 0;

	for (int32 i = 0; i < PairConfigs.Num(); ++i)
	{
		if (!PairConfigs[i].bEnabled)
		{
			continue;
		}

		TargetEpisodes += PairConfigs[i].EpisodesCount;

		if (PairRuntimes.IsValidIndex(i))
		{
			CompletedEpisodes += PairRuntimes[i].CompletedEpisodes;

			if (PairRuntimes[i].bEpisodeRunning)
			{
				RunningPairs++;
			}

			if (PairRuntimes[i].bPairFinished)
			{
				FinishedPairs++;
			}
		}
	}

	const FString Text = FString::Printf(
		TEXT("Experiment: %s | Run: %03d | Episodes: %d / %d | Running pairs: %d | Finished pairs: %d"),
		*UEnum::GetValueAsString(ExperimentState),
		RunId,
		CompletedEpisodes,
		TargetEpisodes,
		RunningPairs,
		FinishedPairs
	);

	GEngine->AddOnScreenDebugMessage(
		987654,
		DebugTextDuration,
		FColor::Green,
		Text
	);
	if (bEditorDemoApplied)
	{
		int64 Actions = 0;
		for (const auto& Runtime : PairRuntimes) Actions += Runtime.TotalExecutedActions;
		const double Wall = ExperimentState == EDSimExperimentState::Running ? FMath::Max(0.001, FPlatformTime::Seconds() - RunWallStartedAt) : 0.0;
		GEngine->AddOnScreenDebugMessage(987655, DebugTextDuration, FColor::Cyan,
			FString::Printf(TEXT("Demo: %d arenas | actions %lld | Q updates %lld | policy v%d | sim %.1fs | wall %.1fs | %.2f actions/s"),
				RunningPairs, Actions, bSharedQLearner ? SharedQ.GetAppliedTransitions() : 0,
				bSharedQLearner ? SharedQ.GetPolicyVersion() : 0,
				RequestedFixedSimulationFPS > 0 ? FixedSimulatedSeconds : GetWorld()->GetTimeSeconds(),
				Wall, Wall > 0.0 ? Actions / Wall : 0.0));
		for (int32 I = 0; I < PairConfigs.Num(); ++I)
		{
			if (!PairConfigs[I].bEnabled || !PairRuntimes.IsValidIndex(I)) continue;
			const auto& Runtime = PairRuntimes[I];
			const FString Algorithm = Runtime.ActiveAlgorithm ? Runtime.ActiveAlgorithm->GetAlgorithmName() :
				Runtime.ActivePolicyBackend ? Runtime.ActivePolicyBackend->GetBackendName() : TEXT("initializing");
			GEngine->AddOnScreenDebugMessage(987660 + I, DebugTextDuration, FColor::White,
				FString::Printf(TEXT("Arena %d: %s | episode %d/%d | actions %lld"), I, *Algorithm,
					Runtime.CurrentEpisodeId, PairConfigs[I].EpisodesCount, Runtime.TotalExecutedActions));
		}
	}
}

void ADSimSimulationManager::StartPairLogic(int32 PairIndex)
{
	TRACE_CPUPROFILER_EVENT_SCOPE(DSim_StartPairLogic);
	if (!PairConfigs.IsValidIndex(PairIndex))
	{
		return;
	}

	const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];

	// Start bot BT logic
	if (IsValid(Config.Bot))
	{
		if (ADSimCharacterAIController* AICon = Cast<ADSimCharacterAIController>(Config.Bot->GetController()))
		{
			AICon->StartEpisodeLogic();
		}
	}

	// Start drone State Tree logic (GoalOnly is an explicit single-arena control).
	if (IsValid(Config.Drone) && !FParse::Param(FCommandLine::Get(), TEXT("DSimGoalOnlyValidation")))
	{
		Config.Drone->StartAutopilotLogic();
	}
}

void ADSimSimulationManager::StopPairLogic(int32 PairIndex)
{
	if (!PairConfigs.IsValidIndex(PairIndex))
	{
		return;
	}

	const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];

	// Stop bot BT logic
	if (IsValid(Config.Bot))
	{
		if (ADSimCharacterAIController* AICon = Cast<ADSimCharacterAIController>(Config.Bot->GetController()))
		{
			AICon->StopEpisodeLogic();
		}
	}

	// Stop drone State Tree logic
	if (IsValid(Config.Drone))
	{
		Config.Drone->StopAutopilotLogic();
	}
}

FString ADSimSimulationManager::BuildEpisodeSummaryFileName(
	const FDSimExperimentPairConfig& Config
) const
{
	const FString Directory = BuildPairDirectory(Config);
	IFileManager::Get().MakeDirectory(*Directory, true);

	return FPaths::ConvertRelativePathToFull(
		Directory / TEXT("episode_summary.csv")
	);
}

void ADSimSimulationManager::AppendEpisodeSummary(
	int32 PairIndex,
	EDSimEpisodeFinishReason FinishReason
)
{
	if (!PairConfigs.IsValidIndex(PairIndex) || !PairRuntimes.IsValidIndex(PairIndex))
	{
		return;
	}

	const FDSimExperimentPairConfig& Config = PairConfigs[PairIndex];
	const FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];

	if (!IsValid(Runtime.ActiveAlgorithm))
	{
		if (!IsValid(Runtime.ActivePolicyBackend)) return;
	}

	FDSimEpisodeSummary ExternalSummary;
	if (!IsValid(Runtime.ActiveAlgorithm))
	{
		ExternalSummary.RunId = RunId;
		ExternalSummary.PairIndex = PairIndex;
		ExternalSummary.ArenaId = Config.ArenaId;
		ExternalSummary.EpisodeId = Runtime.CurrentEpisodeId;
		ExternalSummary.AlgorithmName = Runtime.ActivePolicyBackend->GetBackendName();
		ExternalSummary.StateRepresentationMode = Config.StateRepresentationMode;
		ExternalSummary.FinishReason = FinishReason;
		ExternalSummary.TotalReward = Runtime.LastEpisodeResult.TotalReward;
		ExternalSummary.EpisodeDuration = FParse::Param(FCommandLine::Get(), TEXT("DSimPPOActiveTimerClock"))
			? Runtime.PPOActiveTimerSecondsAtFinish
			: GetWorld() ? GetWorld()->GetTimeSeconds() - Runtime.EpisodeStartedAt - Runtime.PausedWorldSeconds : 0.0f;
		ExternalSummary.TowardGoalCount = Runtime.LastEpisodeResult.TowardGoalCount;
		ExternalSummary.TowardCoverCount = Runtime.LastEpisodeResult.TowardCoverCount;
		ExternalSummary.RandomMoveCount = Runtime.LastEpisodeResult.RandomMoveCount;
	}
	const FDSimEpisodeSummary& Summary = IsValid(Runtime.ActiveAlgorithm)
		? Runtime.ActiveAlgorithm->GetCurrentEpisodeSummary() : ExternalSummary;

	const FString SummaryFile = BuildEpisodeSummaryFileName(Config);
	const bool bFileAlreadyExists = FPaths::FileExists(SummaryFile);
	const uint64 EpisodeKey = (static_cast<uint64>(static_cast<uint32>(PairIndex)) << 32) | static_cast<uint32>(Runtime.CurrentEpisodeId);
	if (WrittenEpisodeKeys.Contains(EpisodeKey))
	{
		RecordPerformanceError(PairIndex, TEXT("DuplicateEpisode"), FString::Printf(TEXT("episode=%d"), Runtime.CurrentEpisodeId));
		return;
	}
	const FString Header = TEXT("RunId,PairIndex,ArenaId,EpisodeId,AlgorithmName,StateMode,FinishReason,TotalReward,EpisodeDuration,TowardGoalCount,TowardCoverCount,RandomMoveCount,OutputTrainingFile,EpisodeWallSeconds,ExecutedActions,ActionsPerSecond,EpisodeSeed,ErrorCount,SaveSucceeded\n");
	if (bFileAlreadyExists && !ValidatedSummaryHeaders.Contains(PairIndex))
	{
		FString Existing;
		if (!FFileHelper::LoadFileToString(Existing, *SummaryFile) || !Existing.StartsWith(Header))
		{
			RecordPerformanceError(PairIndex, TEXT("CsvSchemaMismatch"), SummaryFile);
			return;
		}
	}
	ValidatedSummaryHeaders.Add(PairIndex);
	const double WallSeconds = FMath::Max(0.0, FPlatformTime::Seconds() - Runtime.EpisodeWallStartedAt);
	const int32 ExecutedActions = Runtime.LastEpisodeResult.CompletedActions;
	const double ActionsPerSecond = WallSeconds > 0.0 ? ExecutedActions / WallSeconds : 0.0;
	if (!FMath::IsFinite(WallSeconds) || !FMath::IsFinite(ActionsPerSecond) || !FMath::IsFinite(Summary.TotalReward))
	{
		RecordPerformanceError(PairIndex, TEXT("NonFiniteMetric"), SummaryFile);
		return;
	}

	FString Csv;

	if (!bFileAlreadyExists)
	{
		Csv += Header;
	}

	const FString StateModeString = bSharedQLearner ? (SharedQStateVersion == 2 ?
		TEXT("SharedQ_ThreatAware_v2") : TEXT("SharedQ_V2_GoalXY_CoverBit_100cm"))
		: UEnum::GetValueAsString(Summary.StateRepresentationMode);
	const FString FinishReasonString = UEnum::GetValueAsString(FinishReason);

	Csv += FString::Printf(
		TEXT("%d,%d,%d,%d,%s,%s,%s,%.4f,%.4f,%d,%d,%d,%s,%.6f,%d,%.6f,%d,%d,%d\n"),
		Summary.RunId,
		Summary.PairIndex,
		Summary.ArenaId,
		Summary.EpisodeId,
		*Summary.AlgorithmName,
		*StateModeString,
		*FinishReasonString,
		Summary.TotalReward,
		Summary.EpisodeDuration,
		Summary.TowardGoalCount,
		Summary.TowardCoverCount,
		Summary.RandomMoveCount,
		*Summary.OutputTrainingFile,
		WallSeconds, ExecutedActions, ActionsPerSecond, Runtime.EpisodeScenarioSeed,
		Runtime.EpisodeErrorCount, Runtime.bEpisodeSaveSucceeded ? 1 : 0
	);

	const bool bSummarySaved = FFileHelper::SaveStringToFile(
		Csv,
		*SummaryFile,
		FFileHelper::EEncodingOptions::AutoDetect,
		&IFileManager::Get(),
		bFileAlreadyExists ? FILEWRITE_Append : 0
	);
	if (!bSummarySaved)
	{
		RecordPerformanceError(PairIndex, TEXT("SummarySave"), SummaryFile);
		return;
	}
	WrittenEpisodeKeys.Add(EpisodeKey);

	UE_LOG(LogTemp, Warning,
		TEXT("[SimManager] Episode summary saved: %s"),
		*SummaryFile
	);
}

void ADSimSimulationManager::RecordPerformanceError(int32 PairIndex, const FString& Category, const FString& Context)
{
	++PerformanceErrorCount;
	if (PairRuntimes.IsValidIndex(PairIndex))
	{
		++PairRuntimes[PairIndex].EpisodeErrorCount;
		PairRuntimes[PairIndex].bEpisodeSaveSucceeded = false;
	}
	UE_LOG(LogTemp, Error, TEXT("[PerformanceIntegrity] run=%d pair=%d category=%s context=%s"),
		RunId, PairIndex, *Category, *Context);
}

void ADSimSimulationManager::SampleProcessPerformance()
{
	const double Now = FPlatformTime::Seconds();
	const double SamplingStartedAt = Now;
	const double Interval = Now - LastPerformanceSampleAt;
	if (Interval <= 0.0) return;
#if PLATFORM_WINDOWS
	const double ProcessCpuSeconds = DSimProcessCpuSeconds();
	const double CpuPercent = LastProcessCpuSeconds >= 0.0 && ProcessCpuSeconds >= LastProcessCpuSeconds
		? 100.0 * (ProcessCpuSeconds - LastProcessCpuSeconds) / Interval / FPlatformMisc::NumberOfCoresIncludingHyperthreads()
		: std::numeric_limits<double>::quiet_NaN();
	LastProcessCpuSeconds = ProcessCpuSeconds;
#else
	FPlatformTime::UpdateCPUTime(static_cast<float>(Interval));
	const double CpuPercent = FPlatformTime::GetCPUTime().CPUTimePct;
#endif
	const FPlatformMemoryStats Memory = FPlatformMemory::GetStats();
	const double RamMB = static_cast<double>(Memory.UsedPhysical) / 1048576.0;
	if (!FMath::IsFinite(CpuPercent) || !FMath::IsFinite(RamMB))
	{
		// A failed CPU sample must not spin and report the same stale sample every frame.
		LastPerformanceSampleAt = Now;
		RecordPerformanceError(INDEX_NONE, TEXT("NonFiniteProcessSample"), TEXT("CPU or RAM"));
		return;
	}
	int32 ActiveArenas = 0;
	int32 Episodes = 0;
	int64 Actions = 0;
	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (PairConfigs[PairIndex].bEnabled) ++ActiveArenas;
		if (!PairRuntimes.IsValidIndex(PairIndex)) continue;
		Episodes += PairRuntimes[PairIndex].CompletedEpisodes;
		Actions += PairRuntimes[PairIndex].TotalExecutedActions;
	}
	const FString Path = BuildRunDirectory() / TEXT("performance_samples.csv");
	IFileManager::Get().MakeDirectory(*BuildRunDirectory(), true);
	if (bMemoryAudit)
	{
		int32 ActorCount = 0, ObjectCount = 0, CurrentEpisode = 0;
		for (TActorIterator<AActor> It(GetWorld()); It; ++It) ++ActorCount;
		for (FThreadSafeObjectIterator It; It; ++It) ++ObjectCount;
		UE::Trace::FStatistics TraceStats;
		UE::Trace::GetStatistics(TraceStats);
		if (PerformanceSampleCount % 10 == 0)
			UE_LOG(LogTemp, Display, TEXT("[MemoryNames] tableMB=%.3f entriesMB=%.3f names=%d backlog=%d"),
				FName::GetNameTableMemorySize() / 1048576.0, FName::GetNameEntryMemorySize() / 1048576.0,
				FName::GetNumAnsiNames() + FName::GetNumWideNames(), GLog->IsBacklogEnabled());
		if (PerformanceSampleCount % 10 == 0)
		{
			TMap<FName, int32> Counts;
			for (FThreadSafeObjectIterator It; It; ++It) ++Counts.FindOrAdd(It->GetClass()->GetFName());
			Counts.ValueSort([](int32 A, int32 B) { return A > B; });
			int32 N = 0;
			for (const auto& Item : Counts)
			{
				UE_LOG(LogTemp, Display, TEXT("[MemoryClass] class=%s count=%d"), *Item.Key.ToString(), Item.Value);
				if (++N == 5) break;
			}
		}
		for (const auto& Runtime : PairRuntimes) if (Runtime.bEpisodeRunning) CurrentEpisode = FMath::Max(CurrentEpisode, Runtime.CurrentEpisodeId);
		const FString AuditPath = BuildRunDirectory() / TEXT("memory_samples.csv");
		const bool bAppend = FPaths::FileExists(AuditPath);
		FString Row = bAppend ? TEXT("") : TEXT("ElapsedWallSeconds,EpisodeId,CompletedEpisodes,WorkingSetMB,PrivateCommitMB,SystemCommitUsedMB,SystemCommitLimitMB,SystemPhysicalUsedMB,UObjects,Actors,TraceMemoryMB,TraceCacheMB,WarningHistoryCount\n");
		Row += FString::Printf(TEXT("%.3f,%d,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%d,%d,%.3f,%.3f,%d\n"), Now - RunWallStartedAt, CurrentEpisode, Episodes,
			RamMB, Memory.UsedVirtual / 1048576.0, (Memory.TotalVirtual - Memory.AvailableVirtual) / 1048576.0,
			Memory.TotalVirtual / 1048576.0, (Memory.TotalPhysical - Memory.AvailablePhysical) / 1048576.0, ObjectCount, ActorCount,
			TraceStats.MemoryUsed / 1048576.0, TraceStats.CacheAllocated / 1048576.0,
			GWarn ? GWarn->GetNumWarnings() : -1);
		if (!FFileHelper::SaveStringToFile(Row, *AuditPath, FFileHelper::EEncodingOptions::AutoDetect, &IFileManager::Get(), bAppend ? FILEWRITE_Append : 0))
			RecordPerformanceError(INDEX_NONE, TEXT("MemorySampleSave"), AuditPath);
	}
	const bool bExists = FPaths::FileExists(Path);
	const FString Header = TEXT("ElapsedWallSeconds,ProcessCpuPercent,ProcessRamMB,ActiveArenaCount,TotalCompletedEpisodes,TotalExecutedActions\n");
	if (bExists && PerformanceSampleCount == 0)
	{
		FString Existing;
		if (!FFileHelper::LoadFileToString(Existing, *Path) || !Existing.StartsWith(Header))
		{
			RecordPerformanceError(INDEX_NONE, TEXT("PerformanceSchemaMismatch"), Path);
			return;
		}
	}
	FString Csv = bExists ? TEXT("") : Header;
	Csv += FString::Printf(TEXT("%.6f,%.4f,%.4f,%d,%d,%lld\n"),
		Now - RunWallStartedAt, CpuPercent, RamMB, ActiveArenas, Episodes, Actions);
	if (!FFileHelper::SaveStringToFile(Csv, *Path, FFileHelper::EEncodingOptions::AutoDetect,
		&IFileManager::Get(), bExists ? FILEWRITE_Append : 0))
		RecordPerformanceError(INDEX_NONE, TEXT("PerformanceSampleSave"), Path);
	else
	{
		++PerformanceSampleCount;
		CpuPercentSum += CpuPercent;
		RamMBSum += RamMB;
		PeakCpuPercent = FMath::Max(PeakCpuPercent, CpuPercent);
		PeakRamMB = FMath::Max(PeakRamMB, RamMB);
	}
	LastPerformanceSampleAt = Now;
	PerformanceSamplingWallSeconds += FPlatformTime::Seconds() - SamplingStartedAt;
	if (!bMemoryWarningIssued &&
		((MemoryHeadroomGB > 0 && Memory.AvailableVirtual / 1073741824.0 < MemoryHeadroomGB * 1.5) ||
		 (ProcessCommitLimitGB > 0 && Memory.UsedVirtual / 1073741824.0 > ProcessCommitLimitGB * 0.8)))
	{
		bMemoryWarningIssued = true;
		UE_LOG(LogTemp, Warning, TEXT("[MemoryGuard] WARNING privateMB=%.1f headroomMB=%.1f"), Memory.UsedVirtual / 1048576.0, Memory.AvailableVirtual / 1048576.0);
	}
	if (!bStoppingExperiment && !bMemoryLimitStopped &&
		((MemoryHeadroomGB > 0 && Memory.AvailableVirtual / 1073741824.0 < MemoryHeadroomGB) ||
		 (ProcessCommitLimitGB > 0 && Memory.UsedVirtual / 1073741824.0 > ProcessCommitLimitGB)))
	{
		bMemoryLimitStopped = true;
		UE_LOG(LogTemp, Error, TEXT("[MemoryGuard] STOPPED_MEMORY_LIMIT privateMB=%.1f headroomMB=%.1f"), Memory.UsedVirtual / 1048576.0, Memory.AvailableVirtual / 1048576.0);
		StopExperiment();
		FPlatformMisc::RequestExit(false);
	}
}

void ADSimSimulationManager::WriteRunSummary()
{
	const double WallSeconds = FMath::Max(0.0, FPlatformTime::Seconds() - RunWallStartedAt);
	int32 ActiveArenas = 0, Episodes = 0, Goals = 0, Kills = 0, Crashes = 0, Timeouts = 0;
	int64 Actions = 0;
	int64 TacticalTDUpdates = 0;
	bool bComplete = true;
	TArray<TSharedPtr<FJsonValue>> Algorithms;
	for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
	{
		if (!PairConfigs[PairIndex].bEnabled) continue;
		++ActiveArenas;
		if (!PairRuntimes.IsValidIndex(PairIndex)) { bComplete = false; continue; }
		const FDSimExperimentPairRuntime& Runtime = PairRuntimes[PairIndex];
		Episodes += Runtime.CompletedEpisodes;
		Actions += Runtime.TotalExecutedActions;
		if (DSimTacticalTabularEnabled())
		{
			if (const auto* TD = Cast<UDSimTDQLearningAlgorithmComponent>(Runtime.ActiveAlgorithm))
				TacticalTDUpdates += TD->GetTacticalV1Updates();
			else if (const auto* Sarsa = Cast<UDSimSarsaAlgorithmComponent>(Runtime.ActiveAlgorithm))
				TacticalTDUpdates += Sarsa->GetTacticalV1Updates();
			else if (const auto* DoubleQ = Cast<UDSimDoubleQLearningAlgorithmComponent>(Runtime.ActiveAlgorithm))
				TacticalTDUpdates += DoubleQ->GetTacticalV1Updates();
			else if (const auto* Episodic = Cast<UDSimReinforcementLearningComp>(Runtime.ActiveAlgorithm))
				TacticalTDUpdates += Episodic->GetTacticalV1Updates();
			else bComplete = false;
			bComplete &= Runtime.FixedObservedTransitions == Runtime.TotalExecutedActions;
		}
		Goals += Runtime.GoalReachedCount;
		Kills += Runtime.BotKilledCount;
		Crashes += Runtime.DroneCrashedCount;
		Timeouts += Runtime.TimeoutCount;
		bComplete &= Runtime.CompletedEpisodes >= PairConfigs[PairIndex].EpisodesCount;
		if (!FixedActionBudgets.IsEmpty()) bComplete &= Runtime.TotalExecutedActions == FixedActionBudgets[PairIndex]
			&& Runtime.FixedObservedTransitions == FixedActionBudgets[PairIndex];
		Algorithms.Add(MakeShared<FJsonValueString>(Runtime.ActiveAlgorithm
			? Runtime.ActiveAlgorithm->GetAlgorithmName() : (Runtime.ActivePolicyBackend
				? Runtime.ActivePolicyBackend->GetBackendName() : TEXT("Unknown"))));
	}
	bComplete &= PerformanceErrorCount == 0 && WrittenEpisodeKeys.Num() == Episodes;
	if (DSimTacticalTabularEnabled())
		bComplete &= TacticalTDUpdates == (FParse::Param(FCommandLine::Get(), TEXT("DSimEvaluationOnly")) ? 0 : Actions);
	if (RequestedFixedSimulationFPS > 0) bComplete &= FixedStepMismatchCount == 0;
	FString GitSha = TEXT("unknown");
	FParse::Value(FCommandLine::Get(), TEXT("DSimGitSHA="), GitSha);
	GitSha.TrimStartAndEndInline();
	const TSharedRef<FJsonObject> Json = MakeShared<FJsonObject>();
	Json->SetNumberField(TEXT("RunId"), RunId);
	Json->SetStringField(TEXT("GitSHA"), GitSha);
	Json->SetNumberField(TEXT("ActiveArenaCount"), ActiveArenas);
	Json->SetArrayField(TEXT("Algorithms"), Algorithms);
	Json->SetNumberField(TEXT("TimeScale"), GetWorld() ? GetWorld()->GetWorldSettings()->GetEffectiveTimeDilation() : 1.0);
	Json->SetNumberField(TEXT("WallSeconds"), WallSeconds);
	Json->SetNumberField(TEXT("CompletedEpisodes"), Episodes);
	Json->SetNumberField(TEXT("ExecutedActions"), static_cast<double>(Actions));
	if (DSimTacticalTabularEnabled())
	{
		int32 TacticalStateVersion = 1;
		FParse::Value(FCommandLine::Get(), TEXT("DSimTacticalStateEncodingVersion="), TacticalStateVersion);
		Json->SetStringField(TEXT("TabularStateEncoding"), FString::Printf(TEXT("ObservationV2_SharedQStateV%d"), TacticalStateVersion));
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimTacticalTabularTDV1")))
			Json->SetNumberField(TEXT("TacticalTDV1Updates"), static_cast<double>(TacticalTDUpdates));
		Json->SetNumberField(TEXT("TacticalTabularV1Updates"), static_cast<double>(TacticalTDUpdates));
	}
	Json->SetBoolField(TEXT("IntermediateThreat"), FParse::Param(FCommandLine::Get(), TEXT("DSimIntermediateThreat")));
	if (bSharedQLearner)
	{
		Json->SetBoolField(TEXT("SynchronizedQ"), true);
		Json->SetNumberField(TEXT("SynchronizedQStateVersion"), SharedQStateVersion);
		Json->SetBoolField(TEXT("SynchronizedQEvaluationOnly"), bSharedQEvaluationOnly);
		Json->SetStringField(TEXT("SynchronizationMode"), bSharedQEpisodeBarrier ? TEXT("episodes") : TEXT("transitions"));
		Json->SetNumberField(TEXT("SynchronizationIntervalPerArena"), SharedQInterval);
		Json->SetNumberField(TEXT("PolicyVersion"), SharedQ.GetPolicyVersion());
		Json->SetStringField(TEXT("InitialQHashSHA1"), SharedQInitialHash);
		Json->SetStringField(TEXT("FinalQHashSHA1"), SharedQFinalHash);
		Json->SetNumberField(TEXT("GlobalQUpdates"), bSharedQEvaluationOnly ? 0.0 : static_cast<double>(SharedQ.GetAppliedTransitions()));
		if (bSharedQEvaluationOnly) Json->SetNumberField(TEXT("LoadedPolicyUpdates"), static_cast<double>(SharedQ.GetAppliedTransitions()));
		Json->SetNumberField(TEXT("BarrierCount"), static_cast<double>(SharedQ.GetBarrierCount()));
		Json->SetNumberField(TEXT("BarrierWallSeconds"), SharedQ.GetBarrierSeconds());
		Json->SetNumberField(TEXT("UnattributedRewardTotal"), SharedQUnattributedRewardTotal);
		TArray<TSharedPtr<FJsonValue>> AcceptedCounts;
		TArray<TSharedPtr<FJsonValue>> CommittedCounts;
		if (!SharedQActionBudgets.IsEmpty())
		{
			TArray<TSharedPtr<FJsonValue>> Budgets;
			for (int32 Budget : SharedQActionBudgets) Budgets.Add(MakeShared<FJsonValueNumber>(Budget));
			Json->SetArrayField(TEXT("SynchronizedQActionBudgets"), Budgets);
		}
		if (!bSharedQEvaluationOnly) bComplete &= SharedQ.GetAppliedTransitions() == Actions;
		TArray<TSharedPtr<FJsonValue>> Counts;
		TArray<TSharedPtr<FJsonValue>> SimulationProgress;
		double SumSimulationSeconds = 0.0;
		for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
			if (PairConfigs[PairIndex].bEnabled)
			{
				const FDSimSyncQCollector* Collector = SharedQ.GetCollector(PairIndex);
				AcceptedCounts.Add(MakeShared<FJsonValueNumber>(static_cast<double>(PairRuntimes[PairIndex].SharedQAcceptedActions)));
				CommittedCounts.Add(MakeShared<FJsonValueNumber>(Collector ? static_cast<double>(Collector->CommittedUpdates) : -1.0));
				Counts.Add(MakeShared<FJsonValueNumber>(Collector
					? static_cast<double>(bSharedQEvaluationOnly ? PairRuntimes[PairIndex].TotalExecutedActions : Collector->ExecutedActions) : -1.0));
				const double PairSimSeconds = PairRuntimes[PairIndex].CompletedSimulationSeconds;
				SimulationProgress.Add(MakeShared<FJsonValueNumber>(PairSimSeconds));
				SumSimulationSeconds += PairSimSeconds;
				bComplete &= Collector && (bSharedQEvaluationOnly ||
					(Collector->ExecutedActions == PairRuntimes[PairIndex].TotalExecutedActions &&
					 Collector->CommittedUpdates == Collector->ExecutedActions &&
					 PairRuntimes[PairIndex].SharedQAcceptedActions == Collector->ExecutedActions && Collector->Buffer.IsEmpty()));
				if (SharedQActionBudgets.IsValidIndex(PairIndex))
					bComplete &= PairRuntimes[PairIndex].TotalExecutedActions == SharedQActionBudgets[PairIndex];
			}
		Json->SetArrayField(TEXT("SynchronizedQTransitionsByPair"), Counts);
		Json->SetArrayField(TEXT("SynchronizedQAcceptedActionsByPair"), AcceptedCounts);
		Json->SetArrayField(TEXT("SynchronizedQCommittedUpdatesByPair"), CommittedCounts);
		Json->SetArrayField(TEXT("SynchronizedQSimulationSecondsByPair"), SimulationProgress);
		Json->SetNumberField(TEXT("SynchronizedQSumArenaSimulationSeconds"), SumSimulationSeconds);
	}
	if (RequestedFixedSimulationFPS > 0)
	{
		TArray<TSharedPtr<FJsonValue>> ActiveStepsByPair;
		TArray<TSharedPtr<FJsonValue>> ActiveSecondsByPair;
		for (int32 PairIndex = 0; PairIndex < PairConfigs.Num(); ++PairIndex)
			if (PairConfigs[PairIndex].bEnabled && PairRuntimes.IsValidIndex(PairIndex))
			{
				ActiveStepsByPair.Add(MakeShared<FJsonValueNumber>(static_cast<double>(PairRuntimes[PairIndex].FixedActiveWorldSteps)));
				ActiveSecondsByPair.Add(MakeShared<FJsonValueNumber>(PairRuntimes[PairIndex].FixedActiveSimulatedSeconds));
			}
		Json->SetArrayField(TEXT("FixedActiveWorldStepsByPair"), ActiveStepsByPair);
		Json->SetArrayField(TEXT("FixedActiveSimulatedSecondsByPair"), ActiveSecondsByPair);
		Json->SetNumberField(TEXT("FixedWorldSteps"), static_cast<double>(FixedWorldSteps));
		Json->SetNumberField(TEXT("FixedSimulatedSeconds"), FixedSimulatedSeconds);
		Json->SetNumberField(TEXT("FixedMinStepSeconds"), FixedWorldSteps ? FixedMinStepSeconds : 0.0);
		Json->SetNumberField(TEXT("FixedMaxStepSeconds"), FixedMaxStepSeconds);
		Json->SetNumberField(TEXT("FixedStepMismatchCount"), FixedStepMismatchCount);
		Json->SetNumberField(TEXT("RequestedFixedSimulationFPS"), RequestedFixedSimulationFPS);
		Json->SetStringField(TEXT("FixedClockMode"), bFixedClockPaced ? TEXT("paced") : TEXT("uncapped"));
		Json->SetBoolField(TEXT("QuantizedFixedTimers"), bQuantizeFixedTimers);
		Json->SetBoolField(TEXT("FixedTimeoutProbe"), FParse::Param(FCommandLine::Get(), TEXT("DSimFixedTimeoutProbe")));
		if (const UPhysicsSettings* Physics = UPhysicsSettings::Get())
		{
			Json->SetBoolField(TEXT("ChaosSubsteppingConfigured"), Physics->bSubstepping);
			Json->SetNumberField(TEXT("ChaosMaxSubstepDeltaTime"), Physics->MaxSubstepDeltaTime);
			Json->SetNumberField(TEXT("ChaosMaxSubsteps"), Physics->MaxSubsteps);
		}
		Json->SetNumberField(TEXT("FixedBudgetBoundaryEpisodes"), FixedBoundaryResets);
		Json->SetBoolField(TEXT("FixedActionBudgetMode"), !FixedActionBudgets.IsEmpty());
	}
	Json->SetNumberField(TEXT("AggregateExecutedActionsPerSecond"), WallSeconds > 0.0 ? Actions / WallSeconds : 0.0);
	Json->SetNumberField(TEXT("EpisodesPerSecond"), WallSeconds > 0.0 ? Episodes / WallSeconds : 0.0);
	Json->SetNumberField(TEXT("AverageCpuPercent"), PerformanceSampleCount > 0 ? CpuPercentSum / PerformanceSampleCount : 0.0);
	Json->SetNumberField(TEXT("PeakCpuPercent"), PeakCpuPercent);
	Json->SetNumberField(TEXT("AverageRamMB"), PerformanceSampleCount > 0 ? RamMBSum / PerformanceSampleCount : 0.0);
	Json->SetNumberField(TEXT("PeakRamMB"), PeakRamMB);
	Json->SetNumberField(TEXT("SampleCount"), PerformanceSampleCount);
	Json->SetNumberField(TEXT("PerformanceSamplingWallSeconds"), PerformanceSamplingWallSeconds);
	Json->SetNumberField(TEXT("ErrorCount"), PerformanceErrorCount);
	Json->SetNumberField(TEXT("GoalReached"), Goals);
	Json->SetNumberField(TEXT("BotKilledByDrone"), Kills);
	Json->SetNumberField(TEXT("DroneCrashed"), Crashes);
	Json->SetNumberField(TEXT("Timeout"), Timeouts);
	Json->SetBoolField(TEXT("Complete"), bComplete && !bMemoryLimitStopped);
	Json->SetStringField(TEXT("Status"), bMemoryLimitStopped ? TEXT("STOPPED_MEMORY_LIMIT") : (bComplete ? TEXT("COMPLETED") : TEXT("INCOMPLETE")));
	FString Output;
	const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Output);
	FJsonSerializer::Serialize(Json, Writer);
	const FString Path = BuildRunDirectory() / TEXT("run_summary.json");
	if (!FFileHelper::SaveStringToFile(Output, *Path))
		RecordPerformanceError(INDEX_NONE, TEXT("RunSummarySave"), Path);
}
