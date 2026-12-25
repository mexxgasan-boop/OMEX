#pragma once

#include "Components/ActorComponent.h"
#include "CoreMinimal.h"
#include "Net/Serialization/FastArraySerializer.h"
#include "WhiteoutCore/ItemLedger.h"

#include "WhiteoutItemComponent.generated.h"

/** Типы предметов. Порядок уходит в сеть и в сохранения: новые добавлять только в конец. */
UENUM()
enum class EWhiteoutItem : uint8
{
	None,
	FuelCan,
};

/** Неизменяемые свойства типа предмета. */
struct FWhiteoutItemInfo
{
	FText Name;
	float WeightKg = 0.0f;
	/** Общий предмет: если его владелец отключился, он остаётся на месте, чтобы группа не застряла. */
	bool bShared = false;
};

/** Копия записи серверного реестра, которую видят клиенты. */
USTRUCT()
struct FWhiteoutItemEntry : public FFastArraySerializerItem
{
	GENERATED_BODY()

	UPROPERTY()
	uint32 Id = 0;

	UPROPERTY()
	uint32 HolderId = 0;

	UPROPERTY()
	uint16 Count = 0;

	UPROPERTY()
	uint8 HolderKind = 0;

	UPROPERTY()
	EWhiteoutItem Def = EWhiteoutItem::None;

	bool IsHeldBy(uint32 ParticipantId) const
	{
		return HolderKind == static_cast<uint8>(Whiteout::EHolderKind::Player) && HolderId == ParticipantId;
	}
};

USTRUCT()
struct FWhiteoutItemArray : public FFastArraySerializer
{
	GENERATED_BODY()

	UPROPERTY()
	TArray<FWhiteoutItemEntry> Entries;

	bool NetDeltaSerialize(FNetDeltaSerializeInfo& DeltaParms)
	{
		return FFastArraySerializer::FastArrayDeltaSerialize<FWhiteoutItemEntry, FWhiteoutItemArray>(Entries, DeltaParms, *this);
	}
};

template <>
struct TStructOpsTypeTraits<FWhiteoutItemArray> : public TStructOpsTypeTraitsBase2<FWhiteoutItemArray>
{
	enum
	{
		WithNetDeltaSerializer = true,
	};
};

/**
 * Все предметы игры: на земле, у людей и в ящиках. Реестр (Whiteout::FItemLedger) живёт только
 * на сервере, клиенты получают копию записей для интерфейса и не могут её изменить.
 */
UCLASS()
class WHITEOUT_API UWhiteoutItemComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	/** Больше этого человек не унесёт. */
	static constexpr float CarryLimitKg = 25.0f;

	UWhiteoutItemComponent();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	static const FWhiteoutItemInfo& GetInfo(EWhiteoutItem Def);

	// --- Только сервер ---

	uint32 CreateItem(EWhiteoutItem Def, int32 Count, Whiteout::FHolder Holder);
	Whiteout::EItemResult MoveItem(uint32 ItemId, Whiteout::FHolder From, Whiteout::FHolder To);
	Whiteout::EItemResult ConsumeItem(uint32 ItemId, int32 Count, Whiteout::FHolder From);
	void SetCarryLimit(uint32 ParticipantId);

	// --- Сервер и клиенты ---

	const TArray<FWhiteoutItemEntry>& GetEntries() const { return Published.Entries; }

	/** Первый предмет такого типа у участника или nullptr. */
	const FWhiteoutItemEntry* FindHeld(uint32 ParticipantId, EWhiteoutItem Def) const;

	float GetCarriedKg(uint32 ParticipantId) const;

private:
	/** Переносит изменения реестра в реплицируемую копию. */
	void Publish();

	Whiteout::FItemLedger Ledger;

	UPROPERTY(Replicated)
	FWhiteoutItemArray Published;
};
