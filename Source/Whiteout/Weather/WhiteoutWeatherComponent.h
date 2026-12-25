#pragma once

#include "Components/ActorComponent.h"
#include "CoreMinimal.h"
#include "Engine/EngineTypes.h"
#include "WhiteoutCore/Weather.h"

#include "WhiteoutWeatherComponent.generated.h"

/** Сетевая копия Whiteout::FWeatherState — всё, что передаётся о погоде. */
USTRUCT()
struct FWhiteoutWeatherNet
{
	GENERATED_BODY()

	UPROPERTY()
	double StartTime = 0.0;

	UPROPERTY()
	float FromWindMs = 0.0f;

	UPROPERTY()
	float FromGustFraction = 0.0f;

	UPROPERTY()
	float FromSnowfall = 0.0f;

	UPROPERTY()
	float FromDrift = 0.0f;

	UPROPERTY()
	float FromVisibilityM = 0.0f;

	UPROPERTY()
	float FromTempOffsetC = 0.0f;

	UPROPERTY()
	float Duration = 0.0f;

	UPROPERTY()
	float BaseTempC = 0.0f;

	UPROPERTY()
	float HeadingDeg = 0.0f;

	UPROPERTY()
	uint32 Seed = 0;

	UPROPERTY()
	uint8 To = 0;
};

/** Строка погодной программы: перейти к погоде и подержать её. */
struct FWhiteoutWeatherStep
{
	Whiteout::EWeather Kind = Whiteout::EWeather::CalmFrost;
	float TransitionSeconds = 30.0f;
	float HoldSeconds = 60.0f;
};

/**
 * Погода мира. Сервер передаёт описание перехода один раз при смене погоды, а порывы,
 * видимость и температуру каждый вычисляет сам по общим часам — и получает одно и то же.
 */
UCLASS()
class WHITEOUT_API UWhiteoutWeatherComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UWhiteoutWeatherComponent();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	/** Погода этого мира или nullptr, если игра идёт в чужом режиме. */
	static UWhiteoutWeatherComponent* Find(const UWorld* World);

	Whiteout::FWeatherSample Sample() const { return SampleAt(GetServerTime()); }
	Whiteout::FWeatherSample SampleAt(double ServerTime) const { return Whiteout::EvaluateWeather(Current, ServerTime); }
	const Whiteout::FWeatherState& GetState() const { return Current; }

	// --- Только сервер ---

	/** Сразу устанавливает погоду, без перехода. */
	void SetWeather(Whiteout::EWeather Kind, float BaseTempC, float HeadingDeg, uint32 Seed);
	void ChangeWeather(Whiteout::EWeather Kind, float TransitionSeconds);

	/** Крутит программу по кругу. Пустой список останавливает её. */
	void RunProgram(const TArray<FWhiteoutWeatherStep>& Steps);

private:
	UFUNCTION()
	void OnRep_Net();

	void Publish();
	void NextStep();
	double GetServerTime() const;

	UPROPERTY(ReplicatedUsing = OnRep_Net)
	FWhiteoutWeatherNet Net;

	Whiteout::FWeatherState Current;
	TArray<FWhiteoutWeatherStep> Program;
	int32 ProgramIndex = 0;
	FTimerHandle ProgramTimer;
};
