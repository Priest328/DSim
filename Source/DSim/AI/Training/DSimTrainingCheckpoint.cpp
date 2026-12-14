#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/ML/DSimReinforcementLearningComp.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "JsonObjectConverter.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "HAL/PlatformFileManager.h"
#include "HAL/FileManager.h"
#include "UObject/UnrealType.h"
#if PLATFORM_WINDOWS
#include "Windows/WindowsHWrapper.h"
#endif

bool UDSimBotTrainingAlgorithmComponent::SaveFullCheckpoint(const FString& Path, const FString& Identity)
{
	if (!bSeededTrainingRng || bEvaluationOnly || Identity.IsEmpty() || CurrentEpisodeId <= 0) return false;
	// Existing Q serializer is retained; temporary legacy data is never a committed checkpoint.
	const FString Temp = Path + TEXT(".pending");
	if (!SaveTrainingData(Temp)) return false;
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *Temp) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root)) return false;
	auto State = MakeShared<FJsonObject>();
	State->SetNumberField(TEXT("version"), 1);
	State->SetStringField(TEXT("identity"), Identity);
	int32 ScenarioSeed = 0;
	FParse::Value(FCommandLine::Get(), TEXT("DSimScenarioSeed="), ScenarioSeed);
	State->SetNumberField(TEXT("training_seed_base"), ScenarioSeed);
	State->SetStringField(TEXT("algorithm_class"), GetClass()->GetPathName());
	State->SetNumberField(TEXT("last_completed_episode"), CurrentEpisodeId);
	State->SetNumberField(TEXT("rng_initial_seed"), TrainingInitialSeed);
	State->SetNumberField(TEXT("rng_current_seed"), TrainingRandomStream.GetCurrentSeed());
	for (const TCHAR* Name : {TEXT("CurrentEpsilon"), TEXT("Epsilon"), TEXT("EpsilonMin"), TEXT("EpsilonDecay")})
		if (const auto* Property = FindFProperty<FFloatProperty>(GetClass(), Name))
			State->SetNumberField(Name, Property->GetPropertyValue_InContainer(this));
	ExportCheckpointExtra(State);
	FString Csv;
	if (FFileHelper::LoadFileToString(Csv, *(FPaths::GetPath(Path) / TEXT("episode_summary.csv"))))
		State->SetStringField(TEXT("committed_episode_csv"), Csv);
	Root->SetObjectField(TEXT("resume_state"), State);
	Text.Reset();
	if (!FJsonSerializer::Serialize(Root.ToSharedRef(), TJsonWriterFactory<>::Create(&Text))) return false;
	FTCHARToUTF8 Bytes(*Text);
	TUniquePtr<IFileHandle> File(FPlatformFileManager::Get().GetPlatformFile().OpenWrite(*Temp));
	if (!File || !File->Write(reinterpret_cast<const uint8*>(Bytes.Get()), Bytes.Length()) || !File->Flush(true)) return false;
	File.Reset();
#if PLATFORM_WINDOWS
	// Same-directory rename with write-through; old committed file survives a failed write.
	return ::MoveFileExW(*Temp, *Path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0;
#else
	return IFileManager::Get().Move(*Path, *Temp, true, true);
#endif
}

bool UDSimBotTrainingAlgorithmComponent::LoadFullCheckpoint(const FString& Path, const FString& Identity, int32& LastEpisode)
{
	FString Text;
	TSharedPtr<FJsonObject> Root;
	const TSharedPtr<FJsonObject>* StatePtr = nullptr;
	if (!FFileHelper::LoadFileToString(Text, *Path) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) ||
		!Root->TryGetObjectField(TEXT("resume_state"), StatePtr)) return false;
	const auto State = StatePtr->ToSharedRef();
	double Version = 0, Episode = 0, Initial = 0, Current = 0;
	FString SavedIdentity, Class;
	if (!State->TryGetNumberField(TEXT("version"), Version) || Version != 1 ||
		!State->TryGetStringField(TEXT("identity"), SavedIdentity) || SavedIdentity != Identity ||
		!State->TryGetStringField(TEXT("algorithm_class"), Class) || Class != GetClass()->GetPathName() ||
		!State->TryGetNumberField(TEXT("last_completed_episode"), Episode) || Episode < 1 || Episode != FMath::FloorToDouble(Episode) ||
		!State->TryGetNumberField(TEXT("rng_initial_seed"), Initial) || !State->TryGetNumberField(TEXT("rng_current_seed"), Current)) return false;
	for (double Integer : {Episode, Initial, Current})
		if (!FMath::IsFinite(Integer) || Integer != FMath::FloorToDouble(Integer) || Integer < MIN_int32 || Integer > MAX_int32) return false;
	for (const TCHAR* Name : {TEXT("CurrentEpsilon"), TEXT("Epsilon"), TEXT("EpsilonMin"), TEXT("EpsilonDecay")})
		if (FindFProperty<FFloatProperty>(GetClass(), Name))
		{
			double Value;
			if (!State->TryGetNumberField(Name, Value) || !FMath::IsFinite(Value) || Value < 0 || Value > 1) return false;
		}
	if (!LoadTrainingData(Path) || !ImportCheckpointExtra(State)) return false;
	for (const TCHAR* Name : {TEXT("CurrentEpsilon"), TEXT("Epsilon"), TEXT("EpsilonMin"), TEXT("EpsilonDecay")})
		if (const auto* Property = FindFProperty<FFloatProperty>(GetClass(), Name))
			Property->SetPropertyValue_InContainer(this, State->GetNumberField(Name));
	TrainingInitialSeed = static_cast<int32>(Initial);
	TrainingRandomStream.Initialize(static_cast<int32>(Current));
	bSeededTrainingRng = true;
	LastEpisode = CurrentEpisodeId = static_cast<int32>(Episode);
	return true;
}

void UDSimReinforcementLearningComp::ExportCheckpointExtra(TSharedRef<FJsonObject> State) const
{
	TArray<TSharedPtr<FJsonValue>> Episodes;
	for (const auto& Episode : ReplayBuffer)
	{
		TArray<TSharedPtr<FJsonValue>> Steps;
		for (const auto& Step : Episode)
			Steps.Add(MakeShared<FJsonValueObject>(FJsonObjectConverter::UStructToJsonObject(Step)));
		Episodes.Add(MakeShared<FJsonValueArray>(Steps));
	}
	State->SetArrayField(TEXT("replay_buffer"), Episodes);
}

bool UDSimReinforcementLearningComp::ImportCheckpointExtra(TSharedRef<FJsonObject> State)
{
	const TArray<TSharedPtr<FJsonValue>>* Episodes = nullptr;
	if (!State->TryGetArrayField(TEXT("replay_buffer"), Episodes) || Episodes->Num() > ReplayBufferSize) return false;
	TArray<TArray<FEpisodeStep>> Restored;
	for (const auto& Episode : *Episodes)
	{
		const TArray<TSharedPtr<FJsonValue>>* Steps = nullptr;
		if (!Episode->TryGetArray(Steps)) return false;
		auto& Output = Restored.AddDefaulted_GetRef();
		for (const auto& Value : *Steps)
		{
			if (Value->Type != EJson::Object) return false;
			FEpisodeStep Step;
			if (!FJsonObjectConverter::JsonObjectToUStruct(Value->AsObject().ToSharedRef(), &Step) || !FMath::IsFinite(Step.Reward)) return false;
			Output.Add(Step);
		}
	}
	ReplayBuffer = MoveTemp(Restored);
	return true;
}
