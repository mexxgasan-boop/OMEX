#include "TestKit.h"

#include "WhiteoutCore/ItemLedger.h"
#include "WhiteoutCore/WorkTask.h"

#include <cstdint>
#include <map>
#include <random>

using namespace Whiteout;

namespace
{
	enum : std::uint16_t { Canister = 1, Bread = 2, Battery = 3 };

	std::uint32_t TotalCount(const FItemLedger& Ledger)
	{
		std::uint32_t Total = 0;
		for (const FItem& Item : Ledger.Items())
		{
			Total += Item.Count;
		}
		return Total;
	}
}

// Сценарий 9 из раздела 15 ТЗ: два игрока одновременно берут один предмет.
TEST_CASE(Ledger_TwoPlayersGrabOneItem)
{
	FItemLedger Ledger;
	const FItemId Fuel = Ledger.Create(Canister, 1, 18.0f, FHolder::World());
	EXPECT(Ledger.Move(Fuel, FHolder::World(), FHolder::Player(1)) == EItemResult::Ok);
	EXPECT(Ledger.Move(Fuel, FHolder::World(), FHolder::Player(2)) == EItemResult::NotThere);
	EXPECT(Ledger.Find(Fuel)->Holder == FHolder::Player(1));
	EXPECT(TotalCount(Ledger) == 1U);
}

// Повтор того же запроса после потери связи ничего не дублирует.
TEST_CASE(Ledger_RepeatedRequestIsHarmless)
{
	FItemLedger Ledger;
	const FItemId Food = Ledger.Create(Bread, 6, 0.4f, FHolder::Container(3));
	FItemId Part = 0;
	EXPECT(Ledger.Move(Food, FHolder::Container(3), FHolder::Player(1)) == EItemResult::Ok);
	EXPECT(Ledger.Move(Food, FHolder::Container(3), FHolder::Player(1)) == EItemResult::NotThere);
	EXPECT(Ledger.MovePart(Food, 2, FHolder::Container(3), FHolder::Player(1), Part) == EItemResult::NotThere);
	EXPECT(TotalCount(Ledger) == 6U);
}

TEST_CASE(Ledger_SplitKeepsTotal)
{
	FItemLedger Ledger;
	const FItemId Food = Ledger.Create(Bread, 6, 0.4f, FHolder::Player(1));
	FItemId Part = 0;
	EXPECT(Ledger.MovePart(Food, 2, FHolder::Player(1), FHolder::Player(2), Part) == EItemResult::Ok);
	EXPECT(Part != 0 && Part != Food);
	EXPECT(Ledger.Find(Food)->Count == 4 && Ledger.Find(Part)->Count == 2);
	EXPECT(Ledger.MovePart(Food, 9, FHolder::Player(1), FHolder::Player(2), Part) == EItemResult::BadCount);
	EXPECT(Ledger.MovePart(Food, 0, FHolder::Player(1), FHolder::Player(2), Part) == EItemResult::BadCount);
	EXPECT(TotalCount(Ledger) == 6U);
}

TEST_CASE(Ledger_WeightLimitHolds)
{
	FItemLedger Ledger;
	Ledger.SetCapacity(FHolder::Player(1), 30.0f);
	const FItemId First = Ledger.Create(Canister, 1, 18.0f, FHolder::World());
	const FItemId Second = Ledger.Create(Canister, 1, 18.0f, FHolder::World());
	EXPECT(Ledger.Move(First, FHolder::World(), FHolder::Player(1)) == EItemResult::Ok);
	EXPECT(Ledger.Move(Second, FHolder::World(), FHolder::Player(1)) == EItemResult::TooHeavy);
	EXPECT(Ledger.Find(Second)->Holder == FHolder::World());
	EXPECT_NEAR(Ledger.WeightOf(FHolder::Player(1)), 18.0f, 0.001f);
}

TEST_CASE(Ledger_ConsumeRemovesEmpty)
{
	FItemLedger Ledger;
	const FItemId Food = Ledger.Create(Bread, 2, 0.4f, FHolder::Player(1));
	EXPECT(Ledger.Consume(Food, 1, FHolder::Player(2)) == EItemResult::NotThere); // чужое
	EXPECT(Ledger.Consume(Food, 1, FHolder::Player(1)) == EItemResult::Ok);
	EXPECT(Ledger.Consume(Food, 2, FHolder::Player(1)) == EItemResult::BadCount);
	EXPECT(Ledger.Consume(Food, 1, FHolder::Player(1)) == EItemResult::Ok);
	EXPECT(Ledger.Find(Food) == nullptr);
	EXPECT(Ledger.Consume(Food, 1, FHolder::Player(1)) == EItemResult::UnknownItem);
}

// Шестеро игроков 200 000 раз хватают, делят, передают и тратят всё подряд,
// постоянно ошибаясь в том, где предмет лежит. Количество обязано сходиться всегда.
TEST_CASE(Ledger_SixPlayersFuzz)
{
	std::mt19937 Random(20261225U);
	const auto Pick = [&Random](std::uint32_t Limit) { return static_cast<std::uint32_t>(Random() % Limit); };
	const auto RandomHolder = [&Pick]() -> FHolder
	{
		const std::uint32_t Roll = Pick(10);
		if (Roll < 6) { return FHolder::Player(Roll + 1); }
		if (Roll < 8) { return FHolder::Container(Roll - 5); }
		return FHolder::World();
	};

	FItemLedger Ledger;
	for (std::uint32_t Player = 1; Player <= 6; ++Player)
	{
		Ledger.SetCapacity(FHolder::Player(Player), 40.0f);
	}
	std::uint32_t Expected = 0;
	for (int Index = 0; Index < 40; ++Index)
	{
		const std::uint16_t Count = static_cast<std::uint16_t>(1 + Pick(9));
		Ledger.Create(static_cast<std::uint16_t>(1 + Pick(3)), Count, 0.5f + static_cast<float>(Pick(30)) * 0.1f, FHolder::World());
		Expected += Count;
	}

	int Accepted = 0;
	bool bTotalsMatch = true;
	bool bLimitsHold = true;
	for (int Index = 0; Index < 200000; ++Index)
	{
		const FItemId Id = 1 + Pick(400);
		const FHolder From = RandomHolder();
		const FHolder To = RandomHolder();
		const std::uint16_t Count = static_cast<std::uint16_t>(Pick(5));
		const std::uint32_t Action = Pick(1000);
		if (Action < 600)
		{
			Accepted += Ledger.Move(Id, From, To) == EItemResult::Ok ? 1 : 0;
		}
		else if (Action < 998)
		{
			FItemId Part = 0;
			Accepted += Ledger.MovePart(Id, Count, From, To, Part) == EItemResult::Ok ? 1 : 0;
		}
		else if (Ledger.Consume(Id, Count, From) == EItemResult::Ok)
		{
			Expected -= Count;
		}

		if (Index % 50 == 0)
		{
			bTotalsMatch = bTotalsMatch && TotalCount(Ledger) == Expected;
			for (std::uint32_t Player = 1; Player <= 6; ++Player)
			{
				bLimitsHold = bLimitsHold && Ledger.WeightOf(FHolder::Player(Player)) <= 40.01f;
			}
		}
	}
	std::map<FItemId, int> Seen;
	for (const FItem& Item : Ledger.Items())
	{
		EXPECT(++Seen[Item.Id] == 1);
	}
	EXPECT(bTotalsMatch);
	EXPECT(bLimitsHold);
	EXPECT(TotalCount(Ledger) == Expected);
	EXPECT_MSG(Accepted > 1000, "accepted operations: " + std::to_string(Accepted));
}

TEST_CASE(Ledger_SaveAndRestore)
{
	FItemLedger Ledger;
	const FItemId Fuel = Ledger.Create(Canister, 1, 18.0f, FHolder::Player(2));
	Ledger.Create(Bread, 5, 0.4f, FHolder::Container(1));

	FItemLedger Loaded;
	std::string Error;
	EXPECT(Loaded.Restore(Ledger.Items(), Error));
	EXPECT(Loaded.Find(Fuel)->Holder == FHolder::Player(2));
	const FItemId Fresh = Loaded.Create(Battery, 1, 1.0f, FHolder::World());
	EXPECT(Ledger.Find(Fresh) == nullptr); // номера не пересекаются с сохранёнными
}

// Повреждённое или подделанное сохранение отвергается целиком и ничего не портит.
TEST_CASE(Ledger_RejectsCorruptedSave)
{
	FItemLedger Ledger;
	const FItemId Fuel = Ledger.Create(Canister, 1, 18.0f, FHolder::Player(2));

	std::string Error;
	std::vector<FItem> Doubled = Ledger.Items();
	Doubled.push_back(Doubled.front());
	EXPECT(!Ledger.Restore(Doubled, Error));
	EXPECT(!Error.empty());

	std::vector<FItem> Homeless = { FItem{ 5, Bread, 1, 0.4f, FHolder{} } };
	EXPECT(!Ledger.Restore(Homeless, Error));

	std::vector<FItem> BadWeight = { FItem{ 5, Bread, 1, std::nanf(""), FHolder::World() } };
	EXPECT(!Ledger.Restore(BadWeight, Error));

	EXPECT(Ledger.Find(Fuel) != nullptr && TotalCount(Ledger) == 1U);
}

// Требование 4.1 ТЗ: один справляется с любой обязательной задачей, вместе — быстрее.
TEST_CASE(Work_SoloAlwaysFinishesAndTeamIsFaster)
{
	const auto SecondsWith = [](int Players)
	{
		FWorkTask Task(20.0f, 6);
		for (int Player = 1; Player <= Players; ++Player)
		{
			Task.Join(static_cast<std::uint32_t>(Player), 1.0f);
		}
		float Seconds = 0.0f;
		while (!Task.Advance(0.05f) && Seconds < 1000.0f)
		{
			Seconds += 0.05f;
		}
		return Seconds;
	};

	EXPECT_NEAR(SecondsWith(1), 20.0f, 0.2f);
	for (int Players = 2; Players <= 6; ++Players)
	{
		EXPECT(SecondsWith(Players) < SecondsWith(Players - 1));
	}
	EXPECT_MSG(SecondsWith(6) > 5.0f, "six players must not skip the work entirely");
}

TEST_CASE(Work_CompletesExactlyOnce)
{
	FWorkTask Task(1.0f, 6);
	int Completions = 0;
	for (std::uint32_t Player = 1; Player <= 6; ++Player)
	{
		EXPECT(Task.Join(Player, 1.0f));
	}
	for (int Index = 0; Index < 100; ++Index)
	{
		Completions += Task.Advance(0.1f) ? 1 : 0;
	}
	EXPECT(Completions == 1);
	EXPECT(Task.IsDone());
	EXPECT(!Task.Join(1, 1.0f));
}

TEST_CASE(Work_ProgressSurvivesInterruption)
{
	FWorkTask Task(10.0f, 1);
	EXPECT(!Task.Advance(5.0f)); // никто не работает
	EXPECT(Task.Join(1, 1.0f));
	EXPECT(!Task.Join(2, 1.0f)); // место одно
	Task.Advance(6.0f);
	Task.Leave(1); // отпустил кнопку или отключился
	EXPECT_NEAR(Task.Progress(), 0.6f, 0.001f);
	EXPECT(!Task.Advance(100.0f));
	EXPECT(Task.Join(2, 1.0f));
	EXPECT(Task.Advance(4.1f));
}

TEST_CASE(Work_FrozenHandsAreSlower)
{
	FWorkTask Warm(10.0f, 1);
	FWorkTask Frozen(10.0f, 1);
	Warm.Join(1, 1.0f);
	Frozen.Join(1, 0.4f);
	Warm.Advance(5.0f);
	Frozen.Advance(5.0f);
	EXPECT_NEAR(Warm.Progress(), 0.5f, 0.001f);
	EXPECT_NEAR(Frozen.Progress(), 0.2f, 0.001f);
}
