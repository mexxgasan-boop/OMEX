#pragma once

#include "Containers/Ticker.h"
#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "WhiteoutCore/Weather.h"

#include "WhiteoutTourSubsystem.generated.h"

class APlayerController;

/**
 * Фотообход: снимает сцену с расставленных точек в разную погоду и измеряет скорость кадров.
 * По снимкам видно, какой получилась картинка, а цифры показывают, во сколько она обходится.
 *
 *   -WhiteoutTour=<папка>   куда сложить снимки и tour.json
 *
 * Точки — камеры на карте с тегом Tour. Если их нет, снимается вид из-за спины персонажа.
 */
UCLASS()
class UWhiteoutTourSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

private:
	struct FShot
	{
		TWeakObjectPtr<AActor> Camera;
		FString Place;
		Whiteout::EWeather Weather = Whiteout::EWeather::CalmFrost;
		float AverageMs = 0.0f;
		float WorstMs = 0.0f;
	};

	bool Advance(float DeltaSeconds);
	void PlanShots(const UWorld& World);
	void Begin(const FShot& Shot, APlayerController& Human) const;
	FString GetShotName(int32 Index) const;
	void WriteReport() const;

	FString Folder;
	FTSTicker::FDelegateHandle Ticker;
	TArray<FShot> Shots;
	int32 Current = INDEX_NONE;
	double ShotStartedAt = 0.0;
	double MeasuredMs = 0.0;
	int32 MeasuredFrames = 0;
	bool bPictureTaken = false;
};
