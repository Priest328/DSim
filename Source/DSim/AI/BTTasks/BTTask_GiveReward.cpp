#include "DSim/AI/BTTasks/BTTask_GiveReward.h"

#include "AIController.h"
#include "DSim/AI/DSimCharacterAIController.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/Character/DSimCharacter.h"
#include "BehaviorTree/BlackboardComponent.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

UBTTask_GiveReward::UBTTask_GiveReward()
{
	NodeName = TEXT("Give Training Reward");
}

EBTNodeResult::Type UBTTask_GiveReward::ExecuteTask(
	UBehaviorTreeComponent& OwnerComp,
	uint8* NodeMemory
)
{
	ADSimCharacterAIController* Controller = Cast<ADSimCharacterAIController>(OwnerComp.GetAIOwner());
	if (!IsValid(Controller))
	{
		return bFailIfNoAlgorithm ? EBTNodeResult::Failed : EBTNodeResult::Succeeded;
	}

	ADSimCharacter* Bot = Cast<ADSimCharacter>(Controller->GetPawn());
	if (UDSimBotAgentComponent* Agent = IsValid(Bot) ? Bot->FindComponentByClass<UDSimBotAgentComponent>() : nullptr;
		Agent && Agent->IsEpisodeActive())
	{
		if (FParse::Param(FCommandLine::Get(), TEXT("DSimRewardAudit")))
		{
			const uint8 Action = OwnerComp.GetBlackboardComponent()
				? OwnerComp.GetBlackboardComponent()->GetValueAsEnum(AIBlackboardKeys::CurrentBotAction) : 0;
			UE_LOG(LogTemp, Display, TEXT("[RewardAudit] bot=%s node=%s amount=%.4f step=%d action=%d location=%s"),
				*GetNameSafe(Bot), *GetNodeName(), RewardAmount, Agent->GetNextStepIndex(), Action,
				*Bot->GetActorLocation().ToString());
		}
		// Schema 2 accounts for progress and cover arrival once at the RL transition boundary.
		// The BT task retains its control-flow result but cannot reward repeated execution.
		if (!Agent->UsesRewardSchemaV2()) Agent->AddReward(RewardAmount);
		return bFailEvenIfSucceed ? EBTNodeResult::Failed : EBTNodeResult::Succeeded;
	}

	UDSimBotTrainingAlgorithmComponent* Algorithm = nullptr;

	if (IsValid(Bot))
	{
		Algorithm = Bot->FindComponentByClass<UDSimBotTrainingAlgorithmComponent>();
	}

	if (!IsValid(Algorithm))
	{
		Algorithm = Controller->FindComponentByClass<UDSimBotTrainingAlgorithmComponent>();
	}

	if (!IsValid(Algorithm))
	{
		UE_LOG(LogTemp, Warning, TEXT("[BTTask_GiveReward] No training algorithm found."));
		return bFailIfNoAlgorithm ? EBTNodeResult::Failed : EBTNodeResult::Succeeded;
	}

	Algorithm->AddTrainingReward(RewardAmount);
	Algorithm->RecordTrainingReward(RewardAmount);

	return bFailEvenIfSucceed ? EBTNodeResult::Failed : EBTNodeResult::Succeeded;
}
