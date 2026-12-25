#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerState.h"

#include "WhiteoutPlayerState.generated.h"

/** Участник группы. */
UCLASS()
class WHITEOUT_API AWhiteoutPlayerState : public APlayerState
{
	GENERATED_BODY()

public:
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	/**
	 * Постоянный номер участника, начиная с 1. В отличие от PlayerId переживает отключение
	 * и повторный вход: к нему привязаны вещи и состояние персонажа.
	 */
	uint32 GetParticipantId() const { return ParticipantId; }
	void SetParticipantId(uint32 NewId) { ParticipantId = NewId; }

protected:
	virtual void CopyProperties(APlayerState* PlayerState) override;

private:
	UPROPERTY(Replicated)
	uint32 ParticipantId = 0;
};
