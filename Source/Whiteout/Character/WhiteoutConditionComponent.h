#pragma once

#include "Components/ActorComponent.h"
#include "CoreMinimal.h"
#include "WhiteoutCore/Thermal.h"

#include "WhiteoutConditionComponent.generated.h"

/** Состояние тела в сжатом виде. Видно всем: товарищи замечают, что человек мёрзнет. */
USTRUCT()
struct FWhiteoutConditionNet
{
	GENERATED_BODY()

	UPROPERTY()
	int16 CoreCentiC = 3700;

	UPROPERTY()
	uint8 Stage = 0;

	UPROPERTY()
	uint8 Cause = 0;

	// Доли единицы, 0-255.
	UPROPERTY()
	uint8 Shiver = 0;

	UPROPERTY()
	uint8 Speed = 255;

	UPROPERTY()
	uint8 Hands = 255;

	UPROPERTY()
	uint8 Wetness = 0;

	UPROPERTY()
	uint8 Frostbite = 0;

	UPROPERTY()
	uint8 Energy = 255;

	/** Стоит в помещении: ветер не мешает идти. Решает сервер, чтобы скорость у всех совпадала. */
	UPROPERTY()
	bool bSheltered = false;
};

/** Тело персонажа: сервер четыре раза в секунду считает тепловой баланс и рассылает итог. */
UCLASS()
class WHITEOUT_API UWhiteoutConditionComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UWhiteoutConditionComponent();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	Whiteout::EColdStage GetStage() const { return static_cast<Whiteout::EColdStage>(Net.Stage); }
	Whiteout::EColdCause GetCause() const { return static_cast<Whiteout::EColdCause>(Net.Cause); }
	float GetCoreC() const { return static_cast<float>(Net.CoreCentiC) * 0.01f; }
	float GetShiver() const { return FromByte(Net.Shiver); }
	float GetSpeedFactor() const { return FromByte(Net.Speed); }
	float GetHandFactor() const { return FromByte(Net.Hands); }
	float GetWetness() const { return FromByte(Net.Wetness); }
	float GetFrostbite() const { return FromByte(Net.Frostbite); }
	float GetEnergy() const { return FromByte(Net.Energy); }
	bool IsSheltered() const { return Net.bSheltered; }

	// --- Только сервер ---

	const Whiteout::FThermalBody& GetBody() const { return Body; }
	void RestoreBody(const Whiteout::FThermalBody& Saved) { Body = Saved; }
	void SetClothing(const Whiteout::FClothing& NewClothing) { Clothing = NewClothing; }

private:
	static float FromByte(uint8 Value) { return static_cast<float>(Value) / 255.0f; }

	float GetActivityMet() const;

	UPROPERTY(Replicated)
	FWhiteoutConditionNet Net;

	Whiteout::FThermalBody Body;
	Whiteout::FClothing Clothing = Whiteout::Outfit::Work;
};
