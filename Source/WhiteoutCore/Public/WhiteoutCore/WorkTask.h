#pragma once

#include "WhiteoutCore/Api.h"

#include <cstdint>
#include <vector>

namespace Whiteout
{
	/**
	 * Работа, которую выполняют удержанием кнопки: завести генератор, откопать дверь.
	 * Живёт на сервере. Один человек справится всегда; вместе быстрее, но каждый
	 * следующий помощник даёт меньше прибавки.
	 */
	class FWorkTask
	{
	public:
		WHITEOUTCORE_API FWorkTask(float RequiredSeconds, int MaxWorkers);

		/** SpeedFactor — насколько хорошо слушаются руки (FThermalReport::HandFactor). */
		WHITEOUTCORE_API bool Join(std::uint32_t WorkerId, float SpeedFactor);
		WHITEOUTCORE_API void Leave(std::uint32_t WorkerId);

		/** Возвращает true ровно один раз — в тот шаг, когда работа завершена. */
		WHITEOUTCORE_API bool Advance(float DeltaSeconds);

		WHITEOUTCORE_API void Reset();

		WHITEOUTCORE_API float Progress() const; // 0..1
		bool IsDone() const { return bDone; }
		int WorkerCount() const { return static_cast<int>(Workers.size()); }

		/** Во сколько раз группа быстрее одного: 1 / 1,7 / 2,2 / 2,6 / 2,9 / 3,2. */
		WHITEOUTCORE_API static float TeamSpeed(int WorkerCount);

	private:
		struct FWorker
		{
			std::uint32_t Id = 0;
			float SpeedFactor = 1.0f;
		};

		std::vector<FWorker> Workers;
		float Required = 1.0f;
		float Done = 0.0f;
		int Capacity = 1;
		bool bDone = false;
	};
}
