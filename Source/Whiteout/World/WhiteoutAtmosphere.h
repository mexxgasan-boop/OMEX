#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"

#include "WhiteoutAtmosphere.generated.h"

class AWhiteoutShelter;
class UAudioComponent;
class UDirectionalLightComponent;
class UExponentialHeightFogComponent;
class UMaterialInstanceDynamic;
class UPostProcessComponent;
class USceneComponent;
class USkyAtmosphereComponent;
class USkyLightComponent;
class UStaticMeshComponent;

namespace Whiteout
{
	struct FWeatherSample;
}

/**
 * Всё, что игрок видит и слышит от погоды: луна, небо, туман, летящий снег и ветер.
 * По сети не передаётся: каждый компьютер строит картину сам по общей погоде и своей камере.
 */
UCLASS()
class WHITEOUT_API AWhiteoutAtmosphere : public AActor
{
	GENERATED_BODY()

public:
	AWhiteoutAtmosphere();

	virtual void Tick(float DeltaSeconds) override;

protected:
	virtual void BeginPlay() override;

	/** Освещённость от луны в ясную ночь, лк. Настоящее полнолуние — около 0,25. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	float MoonLux = 0.25f;

	/** Собственный свет снежной мглы, кд/м². */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	FLinearColor MistColor = FLinearColor(0.020f, 0.027f, 0.036f);

private:
	/** Облако летящих частиц: одна модель, материал переставляет хлопья вокруг камеры. */
	struct FFlurry
	{
		FVector BoxCm = FVector::ZeroVector;
		FVector Flow = FVector::ZeroVector; // пройденный путь в долях коробки, 0..1
	};

	void UpdateAir(const Whiteout::FWeatherSample& Now);
	void UpdateFlurry(FFlurry& Flurry, UStaticMeshComponent& Cloud, UMaterialInstanceDynamic* Material, const FVector& Center, const FVector& VelocityCms, float Amount, float DeltaSeconds);
	void UpdateSound(const Whiteout::FWeatherSample& Now, const AWhiteoutShelter* Shelter);
	static void SetLoop(UAudioComponent& Loop, float Volume, float LowPassHz);

	UStaticMeshComponent* AddCloud(const TCHAR* CloudName);
	UAudioComponent* AddLoop(const TCHAR* LoopName);

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USceneComponent> Base;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UDirectionalLightComponent> Moon;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USkyAtmosphereComponent> Sky;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USkyLightComponent> SkyLight;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UExponentialHeightFogComponent> Fog;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UPostProcessComponent> Exposure;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UStaticMeshComponent> SnowfallCloud;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UStaticMeshComponent> DriftCloud;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UAudioComponent> WindLow;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UAudioComponent> WindBody;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UAudioComponent> WindHowl;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UAudioComponent> SnowHiss;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UAudioComponent> RoomTone;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> SnowfallMaterial;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> DriftMaterial;

	FFlurry Snowfall;
	FFlurry Drift;

	/** 0 — камера на улице, 1 — в помещении; меняется плавно, пока игрок проходит дверь. */
	float Indoor = 0.0f;
	float GroundZ = 0.0f;
};
