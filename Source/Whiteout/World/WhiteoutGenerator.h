#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interaction/WhiteoutInteractable.h"
#include "WhiteoutCore/WorkTask.h"

#include "WhiteoutGenerator.generated.h"

class UAudioComponent;
class USceneComponent;
class UStaticMeshComponent;
struct FWhiteoutItemEntry;

/** Генератор: питает лампы и отопление. Заливают из канистры, заводят удержанием — вместе быстрее. */
UCLASS()
class WHITEOUT_API AWhiteoutGenerator : public AActor, public IWhiteoutInteractable
{
	GENERATED_BODY()

public:
	static constexpr float TankLitres = 40.0f;
	static constexpr float CanLitres = 10.0f;

	AWhiteoutGenerator();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	virtual void OnConstruction(const FTransform& Transform) override;
	virtual void Tick(float DeltaSeconds) override;

	bool IsRunning() const { return bRunning; }
	float GetFuelFraction() const { return static_cast<float>(FuelNet) / 255.0f; }
	float GetStartProgress() const { return static_cast<float>(StartProgressNet) / 255.0f; }

	virtual FText GetPrompt(const AWhiteoutCharacter& User) const override;
	virtual uint8 GetInteractionState() const override { return Revision; }
	virtual FVector GetInteractionPoint() const override;
	virtual EWhiteoutInteractResult Interact(AWhiteoutCharacter& User) override;
	virtual void EndHold(AWhiteoutCharacter& User) override;

protected:
	virtual void BeginPlay() override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "WHITEOUT")
	TObjectPtr<UStaticMeshComponent> Body;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	float InitialFuelLitres = 0.0f;

private:
	UFUNCTION()
	void OnRep_Running();

	void SetRunning(bool bNewRunning);

	/** Канистра, из которой этот персонаж может заправить генератор, или nullptr. */
	const FWhiteoutItemEntry* FindFuelFor(const AWhiteoutCharacter& User) const;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USceneComponent> Base;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UAudioComponent> Motor;

	UPROPERTY(ReplicatedUsing = OnRep_Running)
	bool bRunning = false;

	UPROPERTY(Replicated)
	uint8 FuelNet = 0;

	UPROPERTY(Replicated)
	uint8 StartProgressNet = 0;

	/** Номер состояния для проверки «вижу то же, что сервер». */
	UPROPERTY(Replicated)
	uint8 Revision = 0;

	// Только сервер.
	float FuelLitres = 0.0f;
	Whiteout::FWorkTask StartTask{ 9.0f, 3 };
};
