#include "DSim/AI/Training/DSimPythonPolicyBackend.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/AI/Training/DSimWebSocketClient.h"
#include "DSim/AI/Training/DSimSimulationManager.h"
#include "DSim/Libraries/DSimBlueprintFunctionLibrary.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"

namespace
{
	constexpr int32 ProtocolVersion = 1;
	void AddId(const TSharedRef<FJsonObject>& Json, const FDSimStepId& Id)
	{
		Json->SetNumberField(TEXT("run_id"), Id.Agent.RunId);
		Json->SetNumberField(TEXT("pair_index"), Id.Agent.PairIndex);
		Json->SetNumberField(TEXT("episode_id"), Id.EpisodeId);
		Json->SetNumberField(TEXT("step_index"), Id.StepIndex);
	}
	TSharedRef<FJsonObject> MakeMessage(const FString& Type, const FDSimStepId& Id)
	{
		const TSharedRef<FJsonObject> Json = MakeShared<FJsonObject>();
		Json->SetStringField(TEXT("type"), Type);
		Json->SetNumberField(TEXT("protocol_version"), ProtocolVersion);
		Json->SetNumberField(TEXT("schema_version"), 1);
		AddId(Json, Id);
		return Json;
	}
	TArray<TSharedPtr<FJsonValue>> Numbers(const TArray<float>& Values)
	{
		TArray<TSharedPtr<FJsonValue>> Result;
		for (float Value : Values) Result.Add(MakeShared<FJsonValueNumber>(Value));
		return Result;
	}
	TSharedRef<FJsonObject> ActionJson(const FDSimAction& Action)
	{
		const TSharedRef<FJsonObject> Result = MakeShared<FJsonObject>();
		Result->SetStringField(TEXT("kind"), TEXT("discrete"));
		Result->SetNumberField(TEXT("value"), static_cast<uint8>(Action.DiscreteAction));
		return Result;
	}
}

void UDSimPythonPolicyBackend::ConfigureExternal(const FString& Url, float TimeoutSeconds)
{
	Endpoint = Url.IsEmpty() ? TEXT("ws://127.0.0.1:8765") : Url;
	Timeout = FMath::Max(0.1f, TimeoutSeconds);
}

void UDSimPythonPolicyBackend::BeginEpisode(const FDSimStepId& Id)
{
	Super::BeginEpisode(Id);
	CurrentId = Id;
	bEpisodeStarted = bRequestPending = bReady = bFailed = false;
	bEpisodeActive = true;
	WaitStartedAt = FPlatformTime::Seconds();
	if (!IsValid(Transport))
	{
		UDSimBotAgentComponent* Agent = GetTypedOuter<UDSimBotAgentComponent>();
		AActor* Owner = Agent ? Agent->GetOwner() : nullptr;
		if (!Owner) { Fail(TEXT("no agent owner")); return; }
		Transport = NewObject<UDSimWebSocketClient>(Owner);
		Transport->RegisterComponent();
		Transport->OnConnected.AddUObject(this, &UDSimPythonPolicyBackend::HandleConnected);
		Transport->OnText.AddUObject(this, &UDSimPythonPolicyBackend::HandleText);
		Transport->OnFailure.AddUObject(this, &UDSimPythonPolicyBackend::HandleSocketFailure);
		Transport->OnTick.AddUObject(this, &UDSimPythonPolicyBackend::HandleTick);
	}
	if (Transport->IsConnected() && bHelloAcked) SendEpisodeStart();
	else { bHelloAcked = false; Transport->Connect(Endpoint); }
}

void UDSimPythonPolicyBackend::HandleConnected()
{
	bHelloAcked = false;
	Send(MakeMessage(TEXT("hello"), CurrentId));
}

void UDSimPythonPolicyBackend::SendEpisodeStart()
{
	if (bFailed || !bHelloAcked) return;
	UDSimBotAgentComponent* Agent = GetTypedOuter<UDSimBotAgentComponent>();
	const FDSimObservation Observation = Agent ? Agent->Observe() : FDSimObservation();
	ActiveObservationVersion = Observation.SchemaVersion;
	const TSharedRef<FJsonObject> Json = MakeMessage(TEXT("episode_start"), CurrentId);
	Json->SetNumberField(TEXT("schema_version"), ActiveObservationVersion);
	Json->SetNumberField(TEXT("reward_schema_version"), Agent ? Agent->GetRewardSchemaVersion() : 1);
	const TSharedRef<FJsonObject> Rewards = MakeShared<FJsonObject>();
	Rewards->SetNumberField(TEXT("goal_reached"), GoalReward);
	Rewards->SetNumberField(TEXT("bot_killed"), BotKilledReward);
	Rewards->SetNumberField(TEXT("drone_crashed"), DroneCrashedReward);
	Rewards->SetNumberField(TEXT("timeout"), TimeoutReward);
	Json->SetObjectField(TEXT("terminal_rewards"), Rewards);
	TArray<TSharedPtr<FJsonValue>> Features;
	for (const FName& Name : Observation.FeatureNames)
		Features.Add(MakeShared<FJsonValueString>(Name.ToString()));
	Json->SetArrayField(TEXT("observation_features"), Features);
	TArray<float> Scales = {10000.0f, 10000.0f, 10000.0f, 10000.0f, 1000.0f, 1000.0f, 1.0f};
	if (ActiveObservationVersion == 2) Scales.Append({10000.0f, 10000.0f, 10000.0f, 1.0f, 10000.0f, 1.0f});
	Json->SetArrayField(TEXT("observation_scales"), Numbers(Scales));
	bEpisodeStarted = Send(Json);
	WaitStartedAt = FPlatformTime::Seconds();
}

bool UDSimPythonPolicyBackend::SelectAction(const FDSimObservation& Observation, const FDSimActionSpec& Spec, FDSimAction& OutAction)
{
	if (bFailed || !bEpisodeStarted) return false;
	if (bReady)
	{
		OutAction = ReadyAction;
		bReady = false;
		return true;
	}
	if (bRequestPending) return false;
	PendingId = CurrentId;
	PendingSpec = Spec;
	RequestedObservation = Observation;
	const TSharedRef<FJsonObject> Json = MakeMessage(TEXT("action_request"), PendingId);
	Json->SetNumberField(TEXT("schema_version"), Observation.SchemaVersion);
	Json->SetArrayField(TEXT("observation"), Numbers(Observation.Values));
	TArray<TSharedPtr<FJsonValue>> FeatureNames;
	for (const FName& Name : Observation.FeatureNames)
		FeatureNames.Add(MakeShared<FJsonValueString>(Name.ToString()));
	Json->SetArrayField(TEXT("feature_names"), FeatureNames);
	TArray<TSharedPtr<FJsonValue>> Allowed;
	for (EBotAction Action : Spec.DiscreteActions) Allowed.Add(MakeShared<FJsonValueNumber>(static_cast<uint8>(Action)));
	Json->SetArrayField(TEXT("allowed_actions"), Allowed);
	if (!Send(Json)) { Fail(TEXT("action request send failed")); return false; }
	bRequestPending = true;
	WaitStartedAt = FPlatformTime::Seconds();
	return false;
}

void UDSimPythonPolicyBackend::HandleText(const FString& Text)
{
	TSharedPtr<FJsonObject> Json;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
	if (!FJsonSerializer::Deserialize(Reader, Json) || !Json.IsValid()) { Fail(TEXT("invalid JSON")); return; }
	FString Type;
	double Version = 0;
	if (!Json->TryGetStringField(TEXT("type"), Type) || !Json->TryGetNumberField(TEXT("protocol_version"), Version) || Version != ProtocolVersion)
	{ Fail(TEXT("invalid protocol header")); return; }
	if (Type == TEXT("hello_ack"))
	{
		double Schema = -1;
		if (!Json->TryGetNumberField(TEXT("schema_version"), Schema) || Schema != 1)
		{
			Fail(TEXT("hello schema mismatch"));
			return;
		}
		if (bHelloAcked || bFailed || !bEpisodeActive || !IsValid(Transport) || !Transport->IsConnected()) return;
		bHelloAcked = true;
		SendEpisodeStart();
		return;
	}
	if (Type == TEXT("error"))
	{
		FString Code;
		if (!Json->TryGetStringField(TEXT("code"), Code)) Code = TEXT("remote error");
		Fail(Code);
		return;
	}
	if (Type == TEXT("reset_request"))
	{
		double Run = -1, Pair = -1, Episode = -1;
		const bool bValidIds = Json->TryGetNumberField(TEXT("run_id"), Run) &&
			Json->TryGetNumberField(TEXT("pair_index"), Pair) &&
			Json->TryGetNumberField(TEXT("episode_id"), Episode) &&
			Run >= 0 && Pair >= 0 && Episode > 0 &&
			Run == FMath::FloorToDouble(Run) && Pair == FMath::FloorToDouble(Pair) && Episode == FMath::FloorToDouble(Episode);
		UDSimBotAgentComponent* Agent = GetTypedOuter<UDSimBotAgentComponent>();
		ADSimSimulationManager* Manager = Agent ? UDSimBlueprintFunctionLibrary::GetSimulationManager(Agent) : nullptr;
		if (bGymControlled && bHelloAcked && bValidIds && Manager &&
			Manager->RequestGymReset(static_cast<int32>(Pair), static_cast<int32>(Run), static_cast<int32>(Episode))) return;
		const TSharedRef<FJsonObject> Reply = MakeMessage(TEXT("error"), CurrentId);
		Reply->SetStringField(TEXT("code"), TEXT("reset_rejected"));
		Send(Reply);
		return;
	}
	if (Type != TEXT("action_response")) { Fail(TEXT("unexpected message type")); return; }
	double Run = -1, Pair = -1, Episode = -1, Step = -1, Schema = -1;
	if (!Json->TryGetNumberField(TEXT("run_id"), Run) || !Json->TryGetNumberField(TEXT("pair_index"), Pair) ||
		!Json->TryGetNumberField(TEXT("episode_id"), Episode) || !Json->TryGetNumberField(TEXT("step_index"), Step) ||
		!Json->TryGetNumberField(TEXT("schema_version"), Schema)) { Fail(TEXT("missing action identifiers")); return; }
	if (Run != PendingId.Agent.RunId || Pair != PendingId.Agent.PairIndex || Episode != PendingId.EpisodeId || Step != PendingId.StepIndex)
	{
		UE_LOG(LogTemp, Warning, TEXT("[PythonPolicy] Ignoring stale action response"));
		return;
	}
	if (!bEpisodeStarted || bFailed || !bRequestPending || bReady) return; // duplicate or ended episode
	if (Schema != RequestedObservation.SchemaVersion) { Fail(TEXT("schema mismatch")); return; }
	const TSharedPtr<FJsonObject>* ActionJsonPtr = nullptr;
	FString Kind;
	double Value = 0;
	if (!Json->TryGetObjectField(TEXT("action"), ActionJsonPtr) || !(*ActionJsonPtr)->TryGetStringField(TEXT("kind"), Kind) ||
		!(*ActionJsonPtr)->TryGetNumberField(TEXT("value"), Value) || Kind != TEXT("discrete") ||
		Value != FMath::FloorToDouble(Value) || Value < 1 || Value > 3 ||
		!PendingSpec.DiscreteActions.Contains(static_cast<EBotAction>(static_cast<uint8>(Value))))
	{ Fail(TEXT("invalid action")); return; }
	ReadyAction.Kind = EDSimActionKind::Discrete;
	ReadyAction.DiscreteAction = static_cast<EBotAction>(static_cast<uint8>(Value));
	ReadyAction.ContinuousValues.Reset();
	bRequestPending = false;
	bReady = true;
	if (UDSimBotAgentComponent* Agent = GetTypedOuter<UDSimBotAgentComponent>()) Agent->SetBrainPaused(false);
}

void UDSimPythonPolicyBackend::OnTransition(const FDSimStepResult& Result)
{
	CurrentId.StepIndex = Result.Id.StepIndex + 1;
	if (bFailed) return;
	const TSharedRef<FJsonObject> Json = MakeMessage(TEXT("transition"), Result.Id);
	Json->SetNumberField(TEXT("schema_version"), Result.Observation.SchemaVersion);
	Json->SetArrayField(TEXT("observation"), Numbers(Result.StartObservation.Values));
	Json->SetArrayField(TEXT("next_observation"), Numbers(Result.Observation.Values));
	Json->SetObjectField(TEXT("action"), ActionJson(Result.Action));
	Json->SetNumberField(TEXT("reward"), Result.Reward);
	Json->SetBoolField(TEXT("cover_reached"), Result.bCoverReached);
	Json->SetBoolField(TEXT("terminated"), Result.bTerminated);
	Json->SetBoolField(TEXT("truncated"), Result.bTruncated);
	Json->SetBoolField(TEXT("aborted"), Result.bAborted);
	if (!Send(Json)) Fail(TEXT("transition send failed"));
}

void UDSimPythonPolicyBackend::EndEpisode(EDSimEpisodeFinishReason Reason)
{
	switch (Reason)
	{
	case EDSimEpisodeFinishReason::GoalReached: EpisodeReward += GoalReward; break;
	case EDSimEpisodeFinishReason::BotKilledByDrone: EpisodeReward += BotKilledReward; break;
	case EDSimEpisodeFinishReason::DroneCrashed: EpisodeReward += DroneCrashedReward; break;
	case EDSimEpisodeFinishReason::Timeout: EpisodeReward += TimeoutReward; break;
	default: break;
	}
}

void UDSimPythonPolicyBackend::OnEpisodeCompleted(const FDSimEpisodeResult& Result)
{
	if (bEpisodeStarted && bHelloAcked && IsValid(Transport) && Transport->IsConnected())
	{
		const TSharedRef<FJsonObject> Json = MakeMessage(TEXT("episode_end"), Result.Id);
		Json->SetNumberField(TEXT("schema_version"), ActiveObservationVersion);
		Json->SetStringField(TEXT("finish_reason"), UEnum::GetValueAsString(Result.FinishReason));
		Json->SetNumberField(TEXT("total_reward"), Result.TotalReward);
		Json->SetNumberField(TEXT("unassigned_reward"), Result.UnassignedReward);
		Json->SetNumberField(TEXT("action_count"), Result.CompletedActions);
		Json->SetBoolField(TEXT("terminated"), Result.FinishReason == EDSimEpisodeFinishReason::GoalReached ||
			Result.FinishReason == EDSimEpisodeFinishReason::BotKilledByDrone || Result.FinishReason == EDSimEpisodeFinishReason::DroneCrashed);
		Json->SetBoolField(TEXT("truncated"), Result.FinishReason == EDSimEpisodeFinishReason::Timeout);
		Json->SetBoolField(TEXT("aborted"), Result.FinishReason == EDSimEpisodeFinishReason::ExternalPolicyError || Result.FinishReason == EDSimEpisodeFinishReason::StoppedManually);
		Send(Json);
	}
	bEpisodeStarted = false;
	bEpisodeActive = false;
	bRequestPending = bReady = false;
}

bool UDSimPythonPolicyBackend::Send(const TSharedRef<FJsonObject>& Message)
{
	FString Text;
	const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Text);
	FJsonSerializer::Serialize(Message, Writer);
	return IsValid(Transport) && Transport->SendText(Text);
}

void UDSimPythonPolicyBackend::HandleSocketFailure(const FString& Reason)
{
	bHelloAcked = false;
	if (bEpisodeActive) Fail(Reason.IsEmpty() ? TEXT("WebSocket connection failed") : Reason);
}

void UDSimPythonPolicyBackend::HandleTick()
{
	if (bEpisodeActive && !bFailed && !bReady && (!bEpisodeStarted || bRequestPending) &&
		FPlatformTime::Seconds() - WaitStartedAt > Timeout) Fail(TEXT("policy response timeout"));
}

void UDSimPythonPolicyBackend::Fail(const FString& Reason)
{
	if (bFailed) return;
	bFailed = true;
	bRequestPending = bReady = false;
	UE_LOG(LogTemp, Error, TEXT("[PythonPolicy] %s"), *Reason);
	if (bHelloAcked && IsValid(Transport) && Transport->IsConnected())
	{
		const TSharedRef<FJsonObject> Json = MakeMessage(TEXT("error"), CurrentId);
		Json->SetStringField(TEXT("code"), Reason);
		Send(Json);
	}
	OnFailure.Broadcast(Reason);
}
