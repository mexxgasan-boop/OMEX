#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interaction/WhiteoutInteractable.h"

#include "WhiteoutDoor.generated.h"

class UAudioComponent;
class USceneComponent;
class USoundBase;
class UStaticMeshComponent;

/** Дверь. Открытая впускает в помещение мороз (см. AWhiteoutShelter). */
UCLASS()
class WHITEOUT_API AWhiteoutDoor : public AActor, public IWhiteoutInteractable
{
	GENERATED_BODY()

public:
	AWhiteoutDoor();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	virtual void OnConstruction(const FTransform& Transform) override;
	virtual void Tick(float DeltaSeconds) override;

	bool IsOpen() const { return (Moves & 1) != 0; }

	/** Сколько раз дверь открывали и закрывали. По этому числу сетевой тест ловит двойное срабатывание. */
	uint8 GetMoves() const { return Moves; }

	/** Площадь проёма, через который уходит тепло. */
	float GetOpenAreaM2() const { return IsOpen() ? OpeningAreaM2 : 0.0f; }

	virtual FText GetPrompt(const AWhiteoutCharacter& User) const override;
	virtual uint8 GetInteractionState() const override { return Moves; }
	virtual FVector GetInteractionPoint() const override;
	virtual EWhiteoutInteractResult Interact(AWhiteoutCharacter& User) override;

protected:
	virtual void BeginPlay() override;

	/** Полотно двери. Начало координат модели — низ петли, полотно идёт вдоль +Y. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "WHITEOUT")
	TObjectPtr<UStaticMeshComponent> Leaf;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	float OpeningAreaM2 = 2.0f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	float OpenAngleDeg = 105.0f;

private:
	UFUNCTION()
	void OnRep_Moves();

	void StartMoving();
	void ApplyAngle();

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USceneComponent> Frame;

	/** Поворачивается вместе с полотном. */
	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USceneComponent> Hinge;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UAudioComponent> Sound;

	UPROPERTY(Transient)
	TObjectPtr<USoundBase> OpenSound;

	UPROPERTY(Transient)
	TObjectPtr<USoundBase> CloseSound;

	/** Нечётное число — открыта. Одно поле вместо двух: состояние и счётчик не могут разойтись. */
	UPROPERTY(ReplicatedUsing = OnRep_Moves)
	uint8 Moves = 0;

	float AngleDeg = 0.0f;
};
