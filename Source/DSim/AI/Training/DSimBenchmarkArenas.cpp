#include "DSim/AI/Training/DSimSimulationManager.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/Character/DSimCharacter.h"
#include "DSim/Actors/DSimCoverActor.h"
#include "DSim/Actors/DSimGoalActor.h"
#include "DSim/Character/Drone/DSimDronePawn.h"
#include "Engine/StaticMesh.h"
#include "Components/StaticMeshComponent.h"
#include "EngineUtils.h"
#include "NavigationSystem.h"
#include "NavigationPath.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "Misc/FileHelper.h"
#include "HAL/FileManager.h"

void ADSimSimulationManager::ValidateBenchmarkArenas()
{
	TSet<AActor*> References;
	TArray<FVector> Origins;
	for (int32 I=0; I<PairConfigs.Num(); ++I)
	{
		TArray<AActor*> Goals;
		if (PairConfigs[I].Bot)
			for (TActorIterator<AActor> It(GetWorld()); It; ++It)
				if (It->ActorHasTag(PairConfigs[I].Bot->BotEnvironmentTag) && It->IsA(ADSimGoalActor::StaticClass())) Goals.Add(*It);
		if (Goals.Num()!=1) UE_LOG(LogTemp,Fatal,TEXT("[Benchmark] Pair %d must resolve one unique goal"),I);
		Origins.Add(Goals[0]->GetActorLocation());
	}
	TArray<TSharedPtr<FJsonValue>> Rows;
	TArray<FString> BaselineGeometry;
	TArray<FVector> BaselinePositions;
	bool AllValid=true;
	UNavigationSystemV1* Nav=UNavigationSystemV1::GetCurrent(GetWorld());
	for (int32 I=0; I<BenchmarkArenaCount; ++I)
	{
		auto& Config=PairConfigs[I]; auto& Runtime=PairRuntimes[I];
		for (AActor* Actor : {static_cast<AActor*>(Config.Bot.Get()),static_cast<AActor*>(Config.Drone.Get()),Runtime.GoalSnapshot.Actor.Get()})
		{
			if (!IsValid(Actor) || References.Contains(Actor)) UE_LOG(LogTemp,Fatal,TEXT("[Benchmark] Missing/shared actor pair %d"),I);
			References.Add(Actor);
		}
		const FVector Offset=Origins[I]-Origins[0];
		if (I>0 && Offset.Size2D()<15000) UE_LOG(LogTemp,Fatal,TEXT("[Benchmark] Arena separation too small"));
		// Only opt-in runtime snapshots: remove historical spawn-height differences, never save map.
		Runtime.BotSnapshot.InitialTransform=PairRuntimes[0].BotSnapshot.InitialTransform;
		Runtime.BotSnapshot.InitialTransform.AddToTranslation(Offset);
		Runtime.DroneSnapshot.InitialTransform=PairRuntimes[0].DroneSnapshot.InitialTransform;
		Runtime.DroneSnapshot.InitialTransform.AddToTranslation(Offset);
		FNavLocation Start, Goal;
		bool GoalPath=Nav && Nav->ProjectPointToNavigation(Runtime.BotSnapshot.InitialTransform.GetLocation(),Start,FVector(300,300,500));
		// Medium moves the goal +/-1200 cm. The original actor's centre may be off NavMesh.
		for (double Y : {-1200.0,1200.0})
		{
			if (!GoalPath) break;
			GoalPath=Nav->ProjectPointToNavigation(Origins[I]+FVector(0,Y,0),Goal,FVector(300,300,500));
			if (!GoalPath) break;
			auto* Path=UNavigationSystemV1::FindPathToLocationSynchronously(GetWorld(),Start.Location,Goal.Location);
			GoalPath=Path && Path->IsValid() && !Path->IsPartial();
		}
		TArray<FString> Geometry; TArray<FVector> Positions; bool CoverPath=false; int32 Covers=0;
		for (TActorIterator<ADSimCoverActor> It(GetWorld()); It; ++It)
		{
			int32 Nearest=0;
			for (int32 J=1; J<Origins.Num(); ++J)
				if (FVector::DistSquared2D(It->GetActorLocation(),Origins[J])<FVector::DistSquared2D(It->GetActorLocation(),Origins[Nearest])) Nearest=J;
			if (Nearest!=I) continue;
			++Covers; const FVector P=It->GetActorLocation()-Origins[I];
			TArray<UStaticMeshComponent*> Components; It->GetComponents(Components);
			for (auto* C:Components)
			{
				Positions.Add(C->GetComponentLocation()-Origins[I]);
				Geometry.Add(FString::Printf(TEXT("%s|%s|%s|%d|%d"),*GetPathNameSafe(C->GetStaticMesh()),
					*C->GetComponentScale().ToString(),*C->GetComponentRotation().ToString(),
					int32(C->GetCollisionEnabled()),int32(C->GetCollisionResponseToChannel(ECC_Visibility))));
			}
			FNavLocation Cover;
			if (!CoverPath && GoalPath && Nav->ProjectPointToNavigation(It->GetActorLocation(),Cover,FVector(500,500,500)))
			{
				auto* Path=UNavigationSystemV1::FindPathToLocationSynchronously(GetWorld(),Start.Location,Cover.Location);
				CoverPath=Path && Path->IsValid() && !Path->IsPartial();
			}
		}
		if (I==0) { BaselineGeometry=Geometry; BaselinePositions=Positions; }
		bool Equal=Geometry.Num()==BaselineGeometry.Num(); TSet<int32> Matched;
		double MaxDelta=0;
		for (int32 K=0;K<Geometry.Num();++K)
		{
			int32 Best=INDEX_NONE; double Distance=TNumericLimits<double>::Max();
			for (int32 J=0;J<BaselineGeometry.Num();++J)
				if (!Matched.Contains(J) && Geometry[K]==BaselineGeometry[J] && FVector::Dist(Positions[K],BaselinePositions[J])<Distance)
				{ Best=J; Distance=FVector::Dist(Positions[K],BaselinePositions[J]); }
			MaxDelta=FMath::Max(MaxDelta,Distance);
			if (Best==INDEX_NONE || Distance>2.0+1.e-3) Equal=false; // 2 cm plus floating-point tolerance
			if (Best!=INDEX_NONE) Matched.Add(Best);
		}
		auto Row=MakeShared<FJsonObject>(); Row->SetNumberField(TEXT("pair"),I);
		Row->SetStringField(TEXT("bot"),Config.Bot->GetPathName());Row->SetStringField(TEXT("drone"),Config.Drone->GetPathName());
		Row->SetStringField(TEXT("goal"),Runtime.GoalSnapshot.Actor->GetPathName());Row->SetStringField(TEXT("origin"),Origins[I].ToString());
		Row->SetNumberField(TEXT("covers"),Covers);Row->SetBoolField(TEXT("geometry_matches_pair0_2cm"),Equal);
		Row->SetNumberField(TEXT("max_geometry_delta_cm"),MaxDelta);
		Row->SetBoolField(TEXT("goal_path"),GoalPath);Row->SetBoolField(TEXT("cover_path"),CoverPath);
		Rows.Add(MakeShared<FJsonValueObject>(Row));
		UE_LOG(LogTemp,Display,TEXT("[BenchmarkArena] pair=%d covers=%d geometry=%d goal_path=%d cover_path=%d"),I,Covers,Equal,GoalPath,CoverPath);
		AllValid &= Equal && Covers>0 && GoalPath && CoverPath;
	}
	auto Audit=MakeShared<FJsonObject>();Audit->SetArrayField(TEXT("pairs"),Rows);
	Audit->SetNumberField(TEXT("active_arenas"),BenchmarkArenaCount);Audit->SetBoolField(TEXT("map_saved"),false);
	FString Text;FJsonSerializer::Serialize(Audit,TJsonWriterFactory<>::Create(&Text));
	IFileManager::Get().MakeDirectory(*BuildRunDirectory(),true);
	if (!FFileHelper::SaveStringToFile(Text,*(BuildRunDirectory()/TEXT("benchmark_arena_audit.json"))))
		UE_LOG(LogTemp,Fatal,TEXT("[Benchmark] Cannot save arena audit"));
	if (!AllValid) UE_LOG(LogTemp,Fatal,TEXT("[Benchmark] Arena geometry/navigation validation failed; see saved audit"));
}
