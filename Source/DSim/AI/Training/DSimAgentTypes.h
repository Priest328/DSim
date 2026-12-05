#pragma once

#include "CoreMinimal.h"
#include "DSim/AI/Training/DSimTrainingTypes.h"
#include "DSimAgentTypes.generated.h"

UENUM(BlueprintType)
enum class EDSimActionKind : uint8 { Discrete, Continuous };

USTRUCT(BlueprintType)
struct FDSimAgentId
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) int32 RunId = 0;
	UPROPERTY(BlueprintReadOnly) int32 PairIndex = INDEX_NONE;
	UPROPERTY(BlueprintReadOnly) int32 ArenaId = 0;
};

USTRUCT(BlueprintType)
struct FDSimStepId
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FDSimAgentId Agent;
	UPROPERTY(BlueprintReadOnly) int32 EpisodeId = 0;
	UPROPERTY(BlueprintReadOnly) int32 StepIndex = 0;
};

USTRUCT(BlueprintType)
struct FDSimObservation
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) int32 SchemaVersion = 1;
	UPROPERTY(BlueprintReadOnly) TArray<FName> FeatureNames;
	UPROPERTY(BlueprintReadOnly) TArray<float> Values;
};

USTRUCT(BlueprintType)
struct FDSimActionSpec
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) EDSimActionKind Kind = EDSimActionKind::Discrete;
	// Valid policy choices only. Legacy algorithms may still return EBotAction::None (0).
	UPROPERTY(BlueprintReadOnly) TArray<EBotAction> DiscreteActions;
	UPROPERTY(BlueprintReadOnly) TArray<float> ContinuousMinimum;
	UPROPERTY(BlueprintReadOnly) TArray<float> ContinuousMaximum;
};

USTRUCT(BlueprintType)
struct FDSimAction
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) EDSimActionKind Kind = EDSimActionKind::Discrete;
	UPROPERTY(BlueprintReadOnly) EBotAction DiscreteAction = EBotAction::None;
	UPROPERTY(BlueprintReadOnly) TArray<float> ContinuousValues;
};

USTRUCT(BlueprintType)
struct FDSimStepResult
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FDSimStepId Id;
	UPROPERTY(BlueprintReadOnly) FDSimObservation StartObservation;
	UPROPERTY(BlueprintReadOnly) FDSimObservation Observation;
	UPROPERTY(BlueprintReadOnly) FDSimAction Action;
	UPROPERTY(BlueprintReadOnly) float Reward = 0.0f;
	UPROPERTY(BlueprintReadOnly) bool bCoverReached = false;
	UPROPERTY(BlueprintReadOnly) bool bTerminated = false;
	UPROPERTY(BlueprintReadOnly) bool bTruncated = false;
	UPROPERTY(BlueprintReadOnly) bool bAborted = false;
	UPROPERTY(BlueprintReadOnly) EDSimEpisodeFinishReason FinishReason = EDSimEpisodeFinishReason::Unknown;
};

/** Episode completion is not an action transition. UnassignedReward covers time with no pending action. */
USTRUCT(BlueprintType)
struct FDSimEpisodeResult
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FDSimStepId Id;
	UPROPERTY(BlueprintReadOnly) EDSimEpisodeFinishReason FinishReason = EDSimEpisodeFinishReason::Unknown;
	UPROPERTY(BlueprintReadOnly) float TotalReward = 0.0f;
	UPROPERTY(BlueprintReadOnly) float TransitionReward = 0.0f;
	UPROPERTY(BlueprintReadOnly) float UnassignedReward = 0.0f;
	UPROPERTY(BlueprintReadOnly) int32 AcceptedActions = 0;
	UPROPERTY(BlueprintReadOnly) int32 CompletedActions = 0;
	UPROPERTY(BlueprintReadOnly) int32 TowardGoalCount = 0;
	UPROPERTY(BlueprintReadOnly) int32 TowardCoverCount = 0;
	UPROPERTY(BlueprintReadOnly) int32 RandomMoveCount = 0;
};
