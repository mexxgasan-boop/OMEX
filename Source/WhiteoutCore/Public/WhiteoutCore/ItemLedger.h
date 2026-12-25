#pragma once

#include "WhiteoutCore/Api.h"

#include <cstdint>
#include <string>
#include <vector>

namespace Whiteout
{
	using FItemId = std::uint32_t; // 0 — нет предмета

	enum class EHolderKind : std::uint8_t
	{
		Nowhere = 0,
		World = 1,     // лежит на земле; Id не используется
		Player = 2,    // Id — постоянный номер участника, он переживает переподключение
		Container = 3, // Id — номер контейнера на карте
	};

	struct FHolder
	{
		EHolderKind Kind = EHolderKind::Nowhere;
		std::uint32_t Id = 0;

		static FHolder World() { return { EHolderKind::World, 0 }; }
		static FHolder Player(std::uint32_t PlayerId) { return { EHolderKind::Player, PlayerId }; }
		static FHolder Container(std::uint32_t ContainerId) { return { EHolderKind::Container, ContainerId }; }

		friend bool operator==(const FHolder& A, const FHolder& B) { return A.Kind == B.Kind && A.Id == B.Id; }
		friend bool operator!=(const FHolder& A, const FHolder& B) { return !(A == B); }
	};

	struct FItem
	{
		FItemId Id = 0;
		std::uint16_t Def = 0;   // тип предмета
		std::uint16_t Count = 0;
		float UnitWeightKg = 0.0f;
		FHolder Holder;
	};

	enum class EItemResult : std::uint8_t
	{
		Ok = 0,
		UnknownItem = 1,
		NotThere = 2, // предмет уже не там, где думал клиент: его взял кто-то другой
		TooHeavy = 3,
		BadCount = 4,
	};

	/**
	 * Реестр предметов. Живёт только на сервере.
	 *
	 * Предмет — одна запись с одним владельцем, а не копия в чьём-то инвентаре.
	 * Перенос меняет поле Holder, поэтому удвоить предмет невозможно: ни двумя
	 * одновременными запросами, ни повторным, ни переподключением.
	 */
	class FItemLedger
	{
	public:
		WHITEOUTCORE_API FItemId Create(std::uint16_t Def, std::uint16_t Count, float UnitWeightKg, FHolder Holder);

		/** Переносит предмет целиком. From — где предмет находится по мнению просящего. */
		WHITEOUTCORE_API EItemResult Move(FItemId Id, FHolder From, FHolder To);

		/** Отделяет Count единиц и передаёт их To. OutNewId — номер отделённой части. */
		WHITEOUTCORE_API EItemResult MovePart(FItemId Id, std::uint16_t Count, FHolder From, FHolder To, FItemId& OutNewId);

		/** Расходует Count единиц: съесть, залить в бак, поставить деталь. */
		WHITEOUTCORE_API EItemResult Consume(FItemId Id, std::uint16_t Count, FHolder From);

		/** Предел веса. По умолчанию ограничения нет. */
		WHITEOUTCORE_API void SetCapacity(FHolder Holder, float MaxKg);

		WHITEOUTCORE_API const FItem* Find(FItemId Id) const;
		WHITEOUTCORE_API float WeightOf(FHolder Holder) const;
		const std::vector<FItem>& Items() const { return Records; }

		/** Восстанавливает реестр из сохранения. При ошибке прежнее состояние не меняется. */
		WHITEOUTCORE_API bool Restore(const std::vector<FItem>& Saved, std::string& OutError);

	private:
		struct FLimit
		{
			FHolder Holder;
			float MaxKg = 0.0f;
		};

		FItem* FindMutable(FItemId Id);
		EItemResult Check(const FItem* Item, FHolder From) const;
		bool Fits(FHolder To, float ExtraKg) const;

		std::vector<FItem> Records;
		std::vector<FLimit> Limits;
		FItemId NextId = 1;
	};
}
