#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"

#include "WhiteoutLamp.generated.h"

class AWhiteoutGenerator;
class UPointLightComponent;
class USceneComponent;
class UStaticMeshComponent;

/** Лампа. По сети не передаётся: у каждого игрока она сама следит за своим генератором. */
UCLASS()
class WHITEOUT_API AWhiteoutLamp : public AActor
{
	GENERATED_BODY()

public:
	AWhiteoutLamp();

	virtual void OnConstruction(const FTransform& Transform) override;
	virtual void Tick(float DeltaSeconds) override;

	void SetPower(AWhiteoutGenerator* Generator) { Power = Generator; }

protected:
	virtual void BeginPlay() override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "WHITEOUT")
	TObjectPtr<UStaticMeshComponent> Body;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "WHITEOUT")
	TObjectPtr<UPointLightComponent> Light;

	/** Без генератора лампа горит всегда: аварийный свет от аккумулятора. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	TObjectPtr<AWhiteoutGenerator> Power;

	/** Доля яркости, которую съедает мерцание старой проводки. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT", meta = (ClampMin = 0, ClampMax = 1))
	float Flicker = 0.12f;

private:
	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USceneComponent> Mount;

	float FullIntensity = 0.0f;
	/** 0 — погашена, 1 — разгорелась: нить накаливания не включается мгновенно. */
	float Glow = 0.0f;
	uint32 FlickerSeed = 1;
};
