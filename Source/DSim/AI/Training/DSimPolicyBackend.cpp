#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"

void UDSimCppPolicyBackend::Initialize(UDSimBotTrainingAlgorithmComponent* InAlgorithm)
{
	Algorithm = InAlgorithm;
}

void UDSimCppPolicyBackend::SetGoalPosition(const FVector& Goal)
{
	if (IsValid(Algorithm)) Algorithm->SetGoalPosition(Goal);
}

bool UDSimCppPolicyBackend::SelectAction(const FDSimObservation&, const FDSimActionSpec&, FDSimAction& OutAction)
{
	if (!IsValid(Algorithm)) return false;
	OutAction.Kind = EDSimActionKind::Discrete;
	OutAction.DiscreteAction = Algorithm->RequestTrainingAction();
	OutAction.ContinuousValues.Reset();
	return true;
}

void UDSimCppPolicyBackend::RecordAction(const FDSimAction& Action)
{
	if (IsValid(Algorithm)) Algorithm->RecordSelectedAction(Action.DiscreteAction);
}

void UDSimCppPolicyBackend::AddReward(float Reward)
{
	if (!IsValid(Algorithm)) return;
	Algorithm->AddTrainingReward(Reward);
	Algorithm->RecordTrainingReward(Reward);
}

float UDSimCppPolicyBackend::GetEpisodeReward() const
{
	return IsValid(Algorithm) ? Algorithm->GetCurrentEpisodeSummary().TotalReward : 0.0f;
}

void UDSimCppPolicyBackend::EndEpisode(EDSimEpisodeFinishReason Reason)
{
	if (IsValid(Algorithm)) Algorithm->EndEpisode(Reason);
}
