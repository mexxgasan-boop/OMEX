#pragma once

#include "Components/ActorComponent.h"
#include "CoreMinimal.h"
#include "Interaction/WhiteoutInteractable.h"

#include "WhiteoutInteractionComponent.generated.h"

/** Руки персонажа: выбирает объект перед игроком, просит сервер и показывает ответ. */
UCLASS()
class WHITEOUT_API UWhiteoutInteractionComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	/** Насколько далеко дотягивается персонаж, считая от его центра. */
	static constexpr float ReachCm = 230.0f;

	UWhiteoutInteractionComponent();

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	// --- Локальный игрок ---

	AActor* GetFocus() const { return Focus.Get(); }
	void Press();
	void Release();

	/** Просит сервер о действии с конкретным объектом. */
	void Request(AActor& Target);

	/** Последний ответ сервера и время, когда он пришёл. */
	EWhiteoutInteractResult GetLastResult() const { return LastResult; }
	double GetLastResultTime() const { return LastResultTime; }

	// --- Только сервер ---

	bool IsHolding() const { return Held.IsValid(); }

private:
	UFUNCTION(Server, Reliable)
	void ServerInteract(AActor* Target, uint8 SeenState);

	UFUNCTION(Server, Reliable)
	void ServerRelease();

	UFUNCTION(Client, Reliable)
	void ClientResult(EWhiteoutInteractResult Result);

	void UpdateFocus();
	void StopHold();
	EWhiteoutInteractResult TryInteract(AActor* Target, uint8 SeenState);
	bool CanReach(const IWhiteoutInteractable& Target, float SlackCm) const;

	TWeakObjectPtr<AActor> Focus;
	TWeakObjectPtr<AActor> Held;
	EWhiteoutInteractResult LastResult = EWhiteoutInteractResult::Done;
	double LastResultTime = -1000.0;
};
