#include "Prototype/WhiteoutTourSubsystem.h"

#include "Camera/CameraActor.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Game/WhiteoutGameState.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformMemory.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonWriter.h"
#include "UnrealClient.h"
#include "Weather/WhiteoutWeatherComponent.h"
#include "Whiteout.h"

namespace
{
	const FName TourTag(TEXT("Tour"));

	/** Экспозиция, туман и сглаживание должны успокоиться после смены вида. */
	constexpr double SettleSeconds = 4.0;
	constexpr double MeasureSeconds = 3.0;

	/** Время на запись снимка перед следующим видом. */
	constexpr double SaveSeconds = 1.0;

	/** Первые секунды после загрузки движок достраивает шейдеры и текстуры. */
	constexpr double WarmUpSeconds = 15.0;
}

bool UWhiteoutTourSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	FString Path;
	return FParse::Value(FCommandLine::Get(), TEXT("WhiteoutTour="), Path) && Super::ShouldCreateSubsystem(Outer);
}

void UWhiteoutTourSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	FParse::Value(FCommandLine::Get(), TEXT("WhiteoutTour="), Folder);
	Ticker = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateUObject(this, &UWhiteoutTourSubsystem::Advance));
}

void UWhiteoutTourSubsystem::Deinitialize()
{
	FTSTicker::GetCoreTicker().RemoveTicker(Ticker);
	Super::Deinitialize();
}

void UWhiteoutTourSubsystem::PlanShots(const UWorld& World)
{
	using Whiteout::EWeather;
	TArray<AActor*> Cameras;
	for (TActorIterator<ACameraActor> It(&World); It; ++It)
	{
		if (It->ActorHasTag(TourTag))
		{
			Cameras.Add(*It);
		}
	}
	Cameras.Sort([](const AActor& Left, const AActor& Right) { return Left.GetName() < Right.GetName(); });

	// Первая точка показывает все семь состояний погоды, остальные — тихую ночь и бурю.
	const TArray<EWeather> Everything = { EWeather::CalmFrost, EWeather::LightSnow, EWeather::ModerateWind, EWeather::StrongWind, EWeather::Blizzard, EWeather::ExtremeBlizzard, EWeather::Lull };
	const TArray<EWeather> Extremes = { EWeather::LightSnow, EWeather::Blizzard };
	const int32 Places = FMath::Max(Cameras.Num(), 1);
	for (int32 Place = 0; Place < Places; ++Place)
	{
		for (const EWeather Weather : Place == 0 ? Everything : Extremes)
		{
			FShot& Shot = Shots.AddDefaulted_GetRef();
			Shot.Weather = Weather;
			Shot.Camera = Cameras.IsValidIndex(Place) ? Cameras[Place] : nullptr;
			Shot.Place = Shot.Camera.IsValid() ? Shot.Camera->GetName() : FString(TEXT("Player"));
		}
	}
}

bool UWhiteoutTourSubsystem::Advance(float DeltaSeconds)
{
	const UWorld* World = GetGameInstance()->GetWorld();
	APlayerController* Human = GetGameInstance()->GetFirstLocalPlayerController();
	const AWhiteoutGameState* State = World ? World->GetGameState<AWhiteoutGameState>() : nullptr;
	if (!Human || !State || State->GetMissionStartTime() <= 0.0)
	{
		return true;
	}
	const double Now = FPlatformTime::Seconds();
	if (Shots.IsEmpty())
	{
		PlanShots(*World);
		State->GetWeather().RunProgram({});
		ShotStartedAt = Now + WarmUpSeconds;
		return true;
	}
	if (Now < ShotStartedAt)
	{
		return true;
	}
	if (Current == INDEX_NONE)
	{
		Current = 0;
		Begin(Shots[Current], *Human);
		return true;
	}

	FShot& Shot = Shots[Current];
	const double Elapsed = Now - ShotStartedAt;
	if (Elapsed < SettleSeconds)
	{
		return true;
	}
	if (Elapsed < SettleSeconds + MeasureSeconds)
	{
		const float FrameMs = DeltaSeconds * 1000.0f;
		MeasuredMs += FrameMs;
		++MeasuredFrames;
		Shot.WorstMs = FMath::Max(Shot.WorstMs, FrameMs);
		return true;
	}
	if (!bPictureTaken)
	{
		bPictureTaken = true;
		Shot.AverageMs = MeasuredFrames > 0 ? static_cast<float>(MeasuredMs / MeasuredFrames) : 0.0f;
		FScreenshotRequest::RequestScreenshot(FPaths::ConvertRelativePathToFull(Folder / GetShotName(Current)), false, false);
		return true;
	}
	if (Elapsed < SettleSeconds + MeasureSeconds + SaveSeconds)
	{
		return true;
	}

	++Current;
	if (Shots.IsValidIndex(Current))
	{
		ShotStartedAt = Now;
		MeasuredMs = 0.0;
		MeasuredFrames = 0;
		bPictureTaken = false;
		Begin(Shots[Current], *Human);
		return true;
	}
	WriteReport();
	FPlatformMisc::RequestExit(false);
	return false;
}

void UWhiteoutTourSubsystem::Begin(const FShot& Shot, APlayerController& Human) const
{
	if (AActor* Camera = Shot.Camera.Get())
	{
		Human.SetViewTarget(Camera);
	}
	Human.GetWorld()->GetGameState<AWhiteoutGameState>()->GetWeather().SetWeather(Shot.Weather, -30.0f, 35.0f, 1);
}

FString UWhiteoutTourSubsystem::GetShotName(int32 Index) const
{
	const FShot& Shot = Shots[Index];
	return FString::Printf(TEXT("%02d_%s_weather%d.png"), Index + 1, *Shot.Place, static_cast<int32>(Shot.Weather));
}

void UWhiteoutTourSubsystem::WriteReport() const
{
	FString Text;
	const TSharedRef<TJsonWriter<>> Json = TJsonWriterFactory<>::Create(&Text);
	Json->WriteObjectStart();
	Json->WriteValue(TEXT("memoryMb"), static_cast<double>(FPlatformMemory::GetStats().UsedPhysical) / (1024.0 * 1024.0));
	Json->WriteArrayStart(TEXT("shots"));
	for (int32 Index = 0; Index < Shots.Num(); ++Index)
	{
		Json->WriteObjectStart();
		Json->WriteValue(TEXT("file"), GetShotName(Index));
		Json->WriteValue(TEXT("weather"), static_cast<int32>(Shots[Index].Weather));
		Json->WriteValue(TEXT("averageMs"), Shots[Index].AverageMs);
		Json->WriteValue(TEXT("worstMs"), Shots[Index].WorstMs);
		Json->WriteObjectEnd();
	}
	Json->WriteArrayEnd();
	Json->WriteObjectEnd();
	Json->Close();
	FFileHelper::SaveStringToFile(Text, *(Folder / TEXT("tour.json")), FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	UE_LOG(LogWhiteout, Log, TEXT("Tour finished: %d shots"), Shots.Num());
}
