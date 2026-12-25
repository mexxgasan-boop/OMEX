#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "WhiteoutCore/Room.h"

#include "WhiteoutShelter.generated.h"

class AWhiteoutDoor;
class AWhiteoutGenerator;
class UBoxComponent;

/** Помещение: здесь нет ветра и снега, а температура зависит от отопления и открытых дверей. */
UCLASS()
class WHITEOUT_API AWhiteoutShelter : public AActor
{
	GENERATED_BODY()

public:
	AWhiteoutShelter();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	virtual void Tick(float DeltaSeconds) override;

	/** Помещение, внутри которого находится точка, или nullptr — значит, это улица. */
	static const AWhiteoutShelter* FindAt(const UWorld& World, const FVector& Point);

	float GetTempC() const { return static_cast<float>(TempDeciC) * 0.1f; }

	/** Сквозняк из открытых дверей, м/с. */
	float GetDraftMs(float OutdoorWindMs) const;

	/** Сервер: связывает помещение, созданное на ходу, с его дверью и генератором. */
	void Setup(AWhiteoutGenerator* Generator, AWhiteoutDoor* Door);

protected:
	virtual void BeginPlay() override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "WHITEOUT")
	TObjectPtr<UBoxComponent> Volume;

	/** Двери наружу. */
	UPROPERTY(Replicated, EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	TArray<TObjectPtr<AWhiteoutDoor>> Doors;

	/** Питает отопление. Пусто — помещение не отапливается. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	TObjectPtr<AWhiteoutGenerator> Power;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	float HeaterW = 6000.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	float InitialTempC = -12.0f;

private:
	float GetOpenAreaM2() const;

	UPROPERTY(Replicated)
	int16 TempDeciC = 0;

	Whiteout::FRoom Room; // только сервер
};
