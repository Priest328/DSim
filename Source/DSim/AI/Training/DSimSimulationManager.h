#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DSim/AI/Training/DSimTrainingTypes.h"
#include "DSim/AI/Training/DSimAgentTypes.h"
#include "DSim/AI/Training/DSimSynchronizedQCore.h"
#include "DSim/Character/Drone/DSimDronePawn.h"
#include "DSimSimulationManager.generated.h"

class ADSimCharacter;
class UDSimBotTrainingAlgorithmComponent;
class UDSimBotTrainingAlgorithmConfig;
class UDSimPolicyBackend;

UENUM(BlueprintType)
enum class EDSimExperimentState : uint8
{
	Idle     UMETA(DisplayName = "Idle"),
	Running  UMETA(DisplayName = "Running"),
	Finished UMETA(DisplayName = "Finished")
};

UENUM(BlueprintType)
enum class EDSimEditorDemoMode : uint8
{
	Disabled,
	SingleIndependent,
	FourIndependent,
	SharedQ,
	FrozenSharedQ
};

UENUM(BlueprintType)
enum class EDSimEditorDemoClock : uint8
{
	Ordinary,
	PacedFixedStep,
	UncappedFixedStep
};

USTRUCT(BlueprintType)
struct FDSimActorSnapshot
{
	GENERATED_BODY()

	UPROPERTY()
	TObjectPtr<AActor> Actor = nullptr;

	UPROPERTY()
	FTransform InitialTransform = FTransform::Identity;
};

USTRUCT(BlueprintType)
struct FDSimExperimentPairConfig
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Pair")
	bool bEnabled = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Pair")
	int32 ArenaId = 0;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Pair")
	TObjectPtr<ADSimDronePawn> Drone = nullptr;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Pair")
	TObjectPtr<ADSimCharacter> Bot = nullptr;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Experiment", meta = (ClampMin = "1"))
	int32 EpisodesCount = 100;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Experiment", meta = (ClampMin = "1.0"))
	float EpisodeTimeoutSeconds = 30.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Experiment", meta = (ClampMin = "0.0"))
	float DelayBeforeNextEpisode = 0.5f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Drone")
	EDroneControlMode DroneMode = EDroneControlMode::SimplePursuit;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Algorithm")
	TSubclassOf<UDSimBotTrainingAlgorithmComponent> AlgorithmClass;

	// Optional policy. When set, the pair does not require a C++ RL component.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Algorithm")
	TSubclassOf<UDSimPolicyBackend> PolicyBackendClass;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "External Policy")
	FString PolicyServerUrl = TEXT("ws://127.0.0.1:8765");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "External Policy", meta = (ClampMin = "0.1"))
	float PolicyResponseTimeoutSeconds = 5.0f;

	// Each subsequent episode begins only after Gymnasium reset_request.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "External Policy")
	bool bGymControlled = false;

	UPROPERTY(EditAnywhere, Instanced, BlueprintReadWrite, Category = "Algorithm")
	TObjectPtr<UDSimBotTrainingAlgorithmConfig> AlgorithmConfig = nullptr;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Algorithm")
	EDSimStateRepresentationMode StateRepresentationMode = EDSimStateRepresentationMode::TwoD;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Files")
	FString InitialTrainingFile = TEXT("");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Files")
	FString OutputName = TEXT("experiment_pair");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Files")
	bool bLoadInitialTrainingFileOnExperimentStart = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Files")
	bool bSaveTrainingDataAfterEachEpisode = true;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Random")
	int32 RandomSeed = 25;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "External Policy", meta = (ClampMin = "1", ClampMax = "2"))
	int32 ObservationVersion = 1;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "External Policy", meta = (ClampMin = "1", ClampMax = "2"))
	int32 RewardSchemaVersion = 1;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "External Policy")
	bool bStableCover = false;
};

USTRUCT()
struct FDSimExperimentPairRuntime
{
	GENERATED_BODY()

	UPROPERTY()
	bool bEpisodeRunning = false;

	UPROPERTY()
	bool bPairFinished = false;

	UPROPERTY()
	int32 CompletedEpisodes = 0;
	int64 TotalExecutedActions = 0;
	int64 SharedQAcceptedActions = 0;
	double CompletedSimulationSeconds = 0.0;
	double SharedQAttributedTerminalReward = 0.0;
	int64 FixedObservedTransitions = 0;
	int64 FixedActiveWorldSteps = 0;
	double FixedActiveSimulatedSeconds = 0.0;
	int32 GoalReachedCount = 0;
	int32 BotKilledCount = 0;
	int32 DroneCrashedCount = 0;
	int32 TimeoutCount = 0;

	UPROPERTY()
	int32 CurrentEpisodeId = 0;

	UPROPERTY()
	FDSimActorSnapshot DroneSnapshot;

	UPROPERTY()
	FDSimActorSnapshot BotSnapshot;

	UPROPERTY()
	FDSimActorSnapshot GoalSnapshot;

	UPROPERTY()
	TObjectPtr<UDSimBotTrainingAlgorithmComponent> ActiveAlgorithm = nullptr;

	UPROPERTY(Transient)
	TObjectPtr<UDSimPolicyBackend> ActivePolicyBackend = nullptr;

	FDSimEpisodeResult LastEpisodeResult;
	float EpisodeStartedAt = 0.0f;
	float PausedWorldSeconds = 0.0f;
	float PauseBeganAt = 0.0f;
	float TimeoutInitialFrameAdjustment = 0.0f;
	double PPOActiveTimerSecondsAtFinish = 0.0;
	FString GymTimingLedgerRows;
	float BotTimeDilation = 1.0f;
	float DroneTimeDilation = 1.0f;
	bool bDecisionPaused = false;
	bool bBrainPaused = false;
	FRandomStream ScenarioStream;
	int32 EpisodeScenarioSeed = 0;
	double EpisodeWallStartedAt = 0.0;
	int32 EpisodeErrorCount = 0;
	bool bEpisodeSaveSucceeded = true;

	FTimerHandle TimeoutTimerHandle;
	FTimerHandle NextEpisodeTimerHandle;
};

UCLASS()
class DSIM_API ADSimSimulationManager : public AActor
{
	GENERATED_BODY()

public:
	ADSimSimulationManager();

protected:
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaTime) override;

public:
	UFUNCTION(CallInEditor, Category = "DSim|Defense Demo")
	void ApplyEditorDemoPreset();

	UFUNCTION(BlueprintCallable, Category = "DSim|Experiment")
	void StartExperiment();

	UFUNCTION(BlueprintCallable, Category = "DSim|Experiment")
	void StopExperiment();

	UFUNCTION(BlueprintCallable, Category = "DSim|Experiment")
	void StartEpisodeForPair(int32 PairIndex);

	UFUNCTION(BlueprintCallable, Category = "DSim|Experiment")
	void FinishEpisodeForPair(int32 PairIndex, EDSimEpisodeFinishReason FinishReason);

	bool RequestGymReset(int32 PairIndex, int32 RequestedRunId, int32 RequestedEpisodeId);
	void SetPairDecisionPaused(int32 PairIndex, bool bPaused);
	void SchedulePPOPhysicalTerminalProbe(int32 PairIndex);
	void SetPairBrainPaused(int32 PairIndex, bool bPaused);
	bool IsPairDecisionPaused(int32 PairIndex) const;
	bool IsFixedWorkloadQuotaReached(int32 PairIndex) const;
	bool IsSynchronizedPolicyBlocked(int32 PairIndex) const;
	bool IsSynchronizedBarrierWaiting(int32 PairIndex) const;
	bool WouldSynchronizedActionReachBudget(int32 PairIndex, int32 AdditionalCompletedActions) const;
	bool SelectSynchronizedAction(int32 PairIndex, const FDSimObservation& Observation, EBotAction& OutAction);
	void LogSynchronizedActionStage(int32 PairIndex, int32 EpisodeId, int32 StepIndex, const TCHAR* Stage);
	void RecordSynchronizedTransition(const FDSimStepResult& Result, int32 DecisionPolicyVersion, float AttributedUnassignedReward = 0.0f);
	int32 GetSynchronizedPolicyVersion(int32 PairIndex) const;
	float GetSynchronizedTerminalReward(EDSimEpisodeFinishReason Reason) const;
	float ScenarioRandomForBot(AActor* Bot, float Minimum, float Maximum);

	UFUNCTION(BlueprintCallable, Category = "DSim|Events")
	void NotifyBotReachedGoal(AActor* BotActor);

	UFUNCTION(BlueprintCallable, Category = "DSim|Events")
	void NotifyBotKilled(AActor* BotActor);

	UFUNCTION(BlueprintCallable, Category = "DSim|Events")
	void NotifyDroneCrashed(AActor* DroneActor);

	UFUNCTION(BlueprintPure, Category = "DSim|Experiment")
	bool IsExperimentRunning() const { return ExperimentState == EDSimExperimentState::Running; }

private:
	void RestoreEditorDemoClock();
	void ApplyEditorDemoClock();
	bool bEditorDemoClockApplied = false;
	bool bPreviousUseFixedFrameRate = false;
	float PreviousFixedFrameRate = 0.0f;
	bool bPreviousUseFixedTimeStep = false;
	double PreviousFixedDeltaTime = 0.0;
	float PreviousWorldTimeDilation = 1.0f;
	bool bEditorDemoApplied = false;

	void ValidateBenchmarkArenas();
	void HandleFixedWorkloadTransition(const FDSimStepResult& Result);
	void SynchronizeSharedPolicy();
	bool WriteSharedQCheckpoint();
	bool LoadSharedQCheckpoint(const FString& Path);
	bool bSharedQLearner = false;
	bool bSharedQEvaluationOnly = false;
	bool bSharedQScriptedControl = false;
	FString SharedQEvaluationCheckpoint;
	bool bSharedQEpisodeBarrier = false;
	int32 SharedQInterval = 0;
	int32 SharedQStateVersion = 1;
	TArray<int32> SharedQActionBudgets;
	float SharedQAlpha = 0.3f;
	float SharedQGamma = 0.95f;
	float SharedQEpsilon = 0.2f;
	FDSimSynchronizedQCore SharedQ;
	TMap<int32, FRandomStream> SharedQStreams;
	FString SharedBarrierRows;
	FString SharedBarrierPhaseRows;
	FString SharedTransitionRows;
	FString SharedRewardRows;
	FString SharedActionLifecycleRows;
	FString SharedQInitialHash;
	FString SharedQFinalHash;
	double SharedQUnattributedRewardTotal = 0.0;
	int32 BenchmarkArenaCount = 0;
	TArray<int32> FixedActionBudgets;
	int64 FixedWorldSteps = 0;
	double FixedSimulatedSeconds = 0.0;
	double FixedMinStepSeconds = 0.0;
	double FixedMaxStepSeconds = 0.0;
	int32 FixedStepMismatchCount = 0;
	int32 RequestedFixedSimulationFPS = 0;
	bool bFixedClockPaced = false;
	bool bQuantizeFixedTimers = false;
	bool bTraceFixedSteps = false;
	FString FixedStepTraceRows;
	FString FixedTransitionTraceRows;
	FString FixedEventTraceRows;
	UFUNCTION()
	void HandleTraceActorHit(AActor* SelfActor, AActor* OtherActor, FVector NormalImpulse, const FHitResult& Hit);
	int32 FixedBoundaryResets = 0;
	void BuildRuntimes();
	void SaveInitialSnapshots();
	void SaveSnapshot(FDSimActorSnapshot& Snapshot, AActor* Actor) const;
	void ResetActorFromSnapshot(const FDSimActorSnapshot& Snapshot) const;

	UDSimBotTrainingAlgorithmComponent* EnsureAlgorithmForPair(int32 PairIndex);
	void ConfigureDroneForPair(int32 PairIndex);
	void ConfigureAlgorithmForPair(int32 PairIndex);

	void HandleEpisodeTimeout(int32 PairIndex);
	void HandlePPOPhysicalTerminalProbe(int32 PairIndex);
	bool bPPOProbeSawDive = false;
	bool bPPOProbeApproaching = false;
	int32 PPOProbeApproachSteps = 0;
	void ScheduleNextEpisodeForPair(int32 PairIndex);
	void SavePairOutputs(int32 PairIndex, EDSimEpisodeFinishReason FinishReason);

	int32 FindPairIndexByBot(AActor* BotActor) const;
	int32 FindPairIndexByDrone(AActor* DroneActor) const;
	bool AreAllPairsFinished() const;

	FString BuildRunDirectory() const;
	FString BuildPairDirectory(const FDSimExperimentPairConfig& Config) const;
	FString BuildTrainingDataFileName(const FDSimExperimentPairConfig& Config, int32 EpisodeId) const;
	FString BuildTelemetryFileName(const FDSimExperimentPairConfig& Config, int32 EpisodeId) const;

	void DrawDebugInfo() const;

	void StartPairLogic(int32 PairIndex);
	void StopPairLogic(int32 PairIndex);

private:
	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo")
	EDSimEditorDemoMode EditorDemoMode = EDSimEditorDemoMode::Disabled;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "1", ClampMax = "4"))
	int32 EditorDemoSharedArenaCount = 4;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "1", ClampMax = "5"))
	int32 EditorDemoEpisodesPerArena = 1;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "1", ClampMax = "5"))
	int32 EditorDemoSyncEpisodes = 1;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo")
	EDSimEditorDemoClock EditorDemoClock = EDSimEditorDemoClock::Ordinary;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "30", ClampMax = "120"))
	int32 EditorDemoFixedFPS = 60;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "0.1", ClampMax = "4.0"))
	float EditorDemoTimeScale = 1.0f;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo")
	int32 EditorDemoSeed = 12345;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "1", ClampMax = "2"))
	int32 EditorDemoQStateVersion = 1;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "0.0", ClampMax = "1.0"))
	float EditorDemoAlpha = 0.3f;
	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "0.0", ClampMax = "1.0"))
	float EditorDemoGamma = 0.95f;
	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo", meta = (ClampMin = "0.0", ClampMax = "1.0"))
	float EditorDemoEpsilon = 0.2f;

	UPROPERTY(EditAnywhere, Category = "DSim|Defense Demo")
	FString EditorDemoFrozenSharedQCheckpoint;

	void AppendEpisodeSummary(int32 PairIndex, EDSimEpisodeFinishReason FinishReason);
	void SampleProcessPerformance();
	void WriteRunSummary();
	void RecordPerformanceError(int32 PairIndex, const FString& Category, const FString& Context);
	FString BuildEpisodeSummaryFileName(const FDSimExperimentPairConfig& Config) const;

private:
	UPROPERTY(EditAnywhere, Category = "DSim|Experiment")
	bool bStartOnBeginPlay = false;

	UPROPERTY(EditAnywhere, Category = "DSim|Experiment")
	int32 RunId = 1;

	UPROPERTY(EditAnywhere, Category = "DSim|Experiment")
	TArray<FDSimExperimentPairConfig> PairConfigs;

	UPROPERTY(EditAnywhere, Category = "DSim|Debug")
	bool bDrawDebugInfo = true;

	UPROPERTY(EditAnywhere, Category = "DSim|Debug")
	float DebugTextDuration = 0.0f;

	UPROPERTY(VisibleAnywhere, Category = "DSim|Runtime")
	EDSimExperimentState ExperimentState = EDSimExperimentState::Idle;

	UPROPERTY()
	TArray<FDSimExperimentPairRuntime> PairRuntimes;

	bool bStoppingExperiment = false;
	bool bHasStartedExperiment = false;
	double RunWallStartedAt = 0.0;
	double LastProcessCpuSeconds = -1.0;
	double LastPerformanceSampleAt = 0.0;
	double CpuPercentSum = 0.0;
	double RamMBSum = 0.0;
	double PeakCpuPercent = 0.0;
	double PeakRamMB = 0.0;
	int32 PerformanceSampleCount = 0;
	double PerformanceSamplingWallSeconds = 0.0;
	int32 PerformanceErrorCount = 0;
	TSet<uint64> WrittenEpisodeKeys;
	TSet<int32> ValidatedSummaryHeaders;
	bool bUseScenarioSeed = false;
	bool bScenarioSeedOverride = false;
	bool bParallelSeedInterleave = false;
	int32 IndependentReferenceArenaCount = 0;
	bool bSeedTrainingRng = false;
	bool bPerformanceMonitoringEnabled = true;
	bool bMemoryAudit = false;
	bool bMemoryLimitStopped = false;
	bool bMemoryWarningIssued = false;
	FString FullCheckpointIdentity;
	FString ResumeCheckpointPath;
	int32 ResumeEpisodeOffset = 0;
	float MemoryHeadroomGB = 0;
	float ProcessCommitLimitGB = 0;
	int32 ScenarioSeedBase = 0;
	float ScenarioJitter = 0.0f;
	FString ScenarioDifficulty;
	TSet<int32> ScenarioDifficultyPairs;
	float ScenarioDroneOffsetX = 0.0f;
	bool bScenarioDroneOffsetOverride = false;
	void ApplyScenarioDifficulty(int32 PairIndex);
};
