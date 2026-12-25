#include "WhiteoutCore/ItemLedger.h"

#include <algorithm>

namespace Whiteout
{
	namespace
	{
		constexpr float WeightToleranceKg = 0.001f;

		float WeightOfItem(const FItem& Item)
		{
			return Item.UnitWeightKg * static_cast<float>(Item.Count);
		}

		bool IsValidHolder(FHolder Holder)
		{
			switch (Holder.Kind)
			{
			case EHolderKind::World: return true;
			case EHolderKind::Player:
			case EHolderKind::Container: return Holder.Id != 0;
			case EHolderKind::Nowhere: break;
			}
			return false;
		}
	}

	FItemId FItemLedger::Create(std::uint16_t Def, std::uint16_t Count, float UnitWeightKg, FHolder Holder)
	{
		if (Count == 0 || UnitWeightKg < 0.0f || !IsValidHolder(Holder))
		{
			return 0;
		}
		FItem Item;
		Item.Id = NextId++;
		Item.Def = Def;
		Item.Count = Count;
		Item.UnitWeightKg = UnitWeightKg;
		Item.Holder = Holder;
		Records.push_back(Item);
		return Item.Id;
	}

	EItemResult FItemLedger::Move(FItemId Id, FHolder From, FHolder To)
	{
		FItem* Item = FindMutable(Id);
		const EItemResult Status = Check(Item, From);
		if (Status != EItemResult::Ok)
		{
			return Status;
		}
		if (!IsValidHolder(To))
		{
			return EItemResult::NotThere;
		}
		if (From != To && !Fits(To, WeightOfItem(*Item)))
		{
			return EItemResult::TooHeavy;
		}
		Item->Holder = To;
		return EItemResult::Ok;
	}

	EItemResult FItemLedger::MovePart(FItemId Id, std::uint16_t Count, FHolder From, FHolder To, FItemId& OutNewId)
	{
		OutNewId = 0;
		FItem* Item = FindMutable(Id);
		const EItemResult Status = Check(Item, From);
		if (Status != EItemResult::Ok)
		{
			return Status;
		}
		if (Count == 0 || Count > Item->Count)
		{
			return EItemResult::BadCount;
		}
		if (Count == Item->Count)
		{
			const EItemResult Whole = Move(Id, From, To);
			OutNewId = Whole == EItemResult::Ok ? Id : 0;
			return Whole;
		}
		if (!IsValidHolder(To))
		{
			return EItemResult::NotThere;
		}
		if (From != To && !Fits(To, Item->UnitWeightKg * static_cast<float>(Count)))
		{
			return EItemResult::TooHeavy;
		}

		// Create может переместить массив, поэтому сначала меняем исходную запись.
		const std::uint16_t Def = Item->Def;
		const float UnitWeightKg = Item->UnitWeightKg;
		Item->Count = static_cast<std::uint16_t>(Item->Count - Count);
		OutNewId = Create(Def, Count, UnitWeightKg, To);
		return EItemResult::Ok;
	}

	EItemResult FItemLedger::Consume(FItemId Id, std::uint16_t Count, FHolder From)
	{
		FItem* Item = FindMutable(Id);
		const EItemResult Status = Check(Item, From);
		if (Status != EItemResult::Ok)
		{
			return Status;
		}
		if (Count == 0 || Count > Item->Count)
		{
			return EItemResult::BadCount;
		}
		Item->Count = static_cast<std::uint16_t>(Item->Count - Count);
		if (Item->Count == 0)
		{
			Records.erase(Records.begin() + (Item - Records.data()));
		}
		return EItemResult::Ok;
	}

	void FItemLedger::SetCapacity(FHolder Holder, float MaxKg)
	{
		for (FLimit& Limit : Limits)
		{
			if (Limit.Holder == Holder)
			{
				Limit.MaxKg = MaxKg;
				return;
			}
		}
		Limits.push_back({ Holder, MaxKg });
	}

	const FItem* FItemLedger::Find(FItemId Id) const
	{
		const auto Found = std::find_if(Records.begin(), Records.end(), [Id](const FItem& Item) { return Item.Id == Id; });
		return Found == Records.end() ? nullptr : &*Found;
	}

	float FItemLedger::WeightOf(FHolder Holder) const
	{
		float Total = 0.0f;
		for (const FItem& Item : Records)
		{
			if (Item.Holder == Holder)
			{
				Total += WeightOfItem(Item);
			}
		}
		return Total;
	}

	bool FItemLedger::Restore(const std::vector<FItem>& Saved, std::string& OutError)
	{
		std::vector<FItemId> Ids;
		Ids.reserve(Saved.size());
		FItemId MaxId = 0;
		for (const FItem& Item : Saved)
		{
			if (Item.Id == 0 || Item.Count == 0 || !(Item.UnitWeightKg >= 0.0f) || !IsValidHolder(Item.Holder))
			{
				OutError = "item record " + std::to_string(Item.Id) + " is malformed";
				return false;
			}
			Ids.push_back(Item.Id);
			MaxId = std::max(MaxId, Item.Id);
		}
		std::sort(Ids.begin(), Ids.end());
		const auto Twin = std::adjacent_find(Ids.begin(), Ids.end());
		if (Twin != Ids.end())
		{
			OutError = "item " + std::to_string(*Twin) + " is stored twice";
			return false;
		}

		Records = Saved;
		NextId = MaxId + 1;
		OutError.clear();
		return true;
	}

	FItem* FItemLedger::FindMutable(FItemId Id)
	{
		return const_cast<FItem*>(Find(Id));
	}

	EItemResult FItemLedger::Check(const FItem* Item, FHolder From) const
	{
		if (Item == nullptr)
		{
			return EItemResult::UnknownItem;
		}
		return Item->Holder == From ? EItemResult::Ok : EItemResult::NotThere;
	}

	bool FItemLedger::Fits(FHolder To, float ExtraKg) const
	{
		for (const FLimit& Limit : Limits)
		{
			if (Limit.Holder == To)
			{
				return WeightOf(To) + ExtraKg <= Limit.MaxKg + WeightToleranceKg;
			}
		}
		return true;
	}
}
