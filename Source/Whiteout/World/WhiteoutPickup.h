#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interaction/WhiteoutInteractable.h"
#include "Items/WhiteoutItemComponent.h"

#include "WhiteoutPickup.generated.h"

class USceneComponent;
class UStaticMeshComponent;

/**
 * Предмет, который лежит в мире. Сам он ничего не хранит, а только показывает запись реестра:
 * подобрать — значит сменить в ней владельца, после чего этот актор исчезает.
 */
UCLASS()
class WHITEOUT_API AWhiteoutPickup : public AActor, public IWhiteoutInteractable
{
	GENERATED_BODY()

public:
	AWhiteoutPickup();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	/** Сервер: участник оставляет предмет на земле рядом с точкой Near. */
	static AWhiteoutPickup* Drop(UWorld& World, UWhiteoutItemComponent& Items, const FWhiteoutItemEntry& Entry, uint32 ParticipantId, const FVector& Near);

	virtual FText GetPrompt(const AWhiteoutCharacter& User) const override;
	virtual uint8 GetInteractionState() const override { return 0; }
	virtual FVector GetInteractionPoint() const override;
	virtual EWhiteoutInteractResult Interact(AWhiteoutCharacter& User) override;

protected:
	virtual void OnConstruction(const FTransform& Transform) override;
	virtual void BeginPlay() override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "WHITEOUT")
	TObjectPtr<UStaticMeshComponent> Body;

	/** Известен до появления актора у клиента, поэтому по нему можно сразу выбрать модель. */
	UPROPERTY(ReplicatedUsing = OnRep_Def, EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	EWhiteoutItem Def = EWhiteoutItem::FuelCan;

private:
	UFUNCTION()
	void OnRep_Def();

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USceneComponent> Base;

	uint32 ItemId = 0; // только сервер
};
