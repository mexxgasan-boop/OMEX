#include "Items/WhiteoutItemComponent.h"

#include "Net/UnrealNetwork.h"

namespace
{
	uint16 ToCount(int32 Count)
	{
		return static_cast<uint16>(FMath::Clamp(Count, 0, 65535));
	}
}

UWhiteoutItemComponent::UWhiteoutItemComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
	SetIsReplicatedByDefault(true);
}

void UWhiteoutItemComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(UWhiteoutItemComponent, Published);
}

const FWhiteoutItemInfo& UWhiteoutItemComponent::GetInfo(EWhiteoutItem Def)
{
	static const FWhiteoutItemInfo Nothing;
	// 10 литров дизельного топлива и сама канистра.
	static const FWhiteoutItemInfo FuelCan{ NSLOCTEXT("Whiteout", "ItemFuelCan", "Канистра с топливом"), 10.0f, true };

	switch (Def)
	{
	case EWhiteoutItem::FuelCan:
		return FuelCan;
	case EWhiteoutItem::None:
		break;
	}
	return Nothing;
}

uint32 UWhiteoutItemComponent::CreateItem(EWhiteoutItem Def, int32 Count, Whiteout::FHolder Holder)
{
	const uint32 ItemId = Ledger.Create(static_cast<uint16>(Def), ToCount(FMath::Max(Count, 1)), GetInfo(Def).WeightKg, Holder);
	Publish();
	return ItemId;
}

Whiteout::EItemResult UWhiteoutItemComponent::MoveItem(uint32 ItemId, Whiteout::FHolder From, Whiteout::FHolder To)
{
	const Whiteout::EItemResult Result = Ledger.Move(ItemId, From, To);
	Publish();
	return Result;
}

Whiteout::EItemResult UWhiteoutItemComponent::ConsumeItem(uint32 ItemId, int32 Count, Whiteout::FHolder From)
{
	const Whiteout::EItemResult Result = Ledger.Consume(ItemId, ToCount(Count), From);
	Publish();
	return Result;
}

void UWhiteoutItemComponent::SetCarryLimit(uint32 ParticipantId)
{
	Ledger.SetCapacity(Whiteout::FHolder::Player(ParticipantId), CarryLimitKg);
}

const FWhiteoutItemEntry* UWhiteoutItemComponent::FindHeld(uint32 ParticipantId, EWhiteoutItem Def) const
{
	return Published.Entries.FindByPredicate([ParticipantId, Def](const FWhiteoutItemEntry& Entry)
	{
		return Entry.Def == Def && Entry.IsHeldBy(ParticipantId);
	});
}

float UWhiteoutItemComponent::GetCarriedKg(uint32 ParticipantId) const
{
	float TotalKg = 0.0f;
	for (const FWhiteoutItemEntry& Entry : Published.Entries)
	{
		if (Entry.IsHeldBy(ParticipantId))
		{
			TotalKg += GetInfo(Entry.Def).WeightKg * static_cast<float>(Entry.Count);
		}
	}
	return TotalKg;
}

void UWhiteoutItemComponent::Publish()
{
	const int32 Removed = Published.Entries.RemoveAll([this](const FWhiteoutItemEntry& Entry)
	{
		return Ledger.Find(Entry.Id) == nullptr;
	});
	if (Removed > 0)
	{
		Published.MarkArrayDirty();
	}

	for (const Whiteout::FItem& Item : Ledger.Items())
	{
		const uint32 ItemId = Item.Id;
		FWhiteoutItemEntry* Entry = Published.Entries.FindByPredicate([ItemId](const FWhiteoutItemEntry& Candidate)
		{
			return Candidate.Id == ItemId;
		});
		const uint8 HolderKind = static_cast<uint8>(Item.Holder.Kind);
		if (Entry && Entry->HolderKind == HolderKind && Entry->HolderId == Item.Holder.Id && Entry->Count == Item.Count)
		{
			continue;
		}
		if (!Entry)
		{
			Entry = &Published.Entries.AddDefaulted_GetRef();
			Entry->Id = ItemId;
			Entry->Def = static_cast<EWhiteoutItem>(Item.Def);
		}
		Entry->HolderKind = HolderKind;
		Entry->HolderId = Item.Holder.Id;
		Entry->Count = Item.Count;
		Published.MarkItemDirty(*Entry);
	}
}
