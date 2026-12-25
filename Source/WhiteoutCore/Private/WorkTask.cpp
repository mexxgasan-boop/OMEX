#include "WhiteoutCore/WorkTask.h"

#include <algorithm>

namespace Whiteout
{
	FWorkTask::FWorkTask(float RequiredSeconds, int MaxWorkers)
		: Required(std::max(RequiredSeconds, 0.01f))
		, Capacity(std::max(MaxWorkers, 1))
	{
	}

	bool FWorkTask::Join(std::uint32_t WorkerId, float SpeedFactor)
	{
		if (bDone)
		{
			return false;
		}
		const float Factor = std::clamp(SpeedFactor, 0.1f, 1.0f);
		for (FWorker& Worker : Workers)
		{
			if (Worker.Id == WorkerId)
			{
				Worker.SpeedFactor = Factor;
				return true;
			}
		}
		if (WorkerCount() >= Capacity)
		{
			return false;
		}
		Workers.push_back({ WorkerId, Factor });
		return true;
	}

	void FWorkTask::Leave(std::uint32_t WorkerId)
	{
		Workers.erase(std::remove_if(Workers.begin(), Workers.end(),
			[WorkerId](const FWorker& Worker) { return Worker.Id == WorkerId; }), Workers.end());
	}

	bool FWorkTask::Advance(float DeltaSeconds)
	{
		if (bDone || Workers.empty())
		{
			return false;
		}
		float FactorSum = 0.0f;
		for (const FWorker& Worker : Workers)
		{
			FactorSum += Worker.SpeedFactor;
		}
		const float AverageFactor = FactorSum / static_cast<float>(Workers.size());
		Done += std::max(DeltaSeconds, 0.0f) * TeamSpeed(WorkerCount()) * AverageFactor;
		if (Done < Required)
		{
			return false;
		}
		Done = Required;
		bDone = true;
		Workers.clear();
		return true;
	}

	void FWorkTask::Reset()
	{
		Workers.clear();
		Done = 0.0f;
		bDone = false;
	}

	float FWorkTask::Progress() const
	{
		return std::clamp(Done / Required, 0.0f, 1.0f);
	}

	float FWorkTask::TeamSpeed(int WorkerCount)
	{
		constexpr float Table[] = { 0.0f, 1.0f, 1.7f, 2.2f, 2.6f, 2.9f, 3.2f };
		constexpr int Last = static_cast<int>(sizeof(Table) / sizeof(Table[0])) - 1;
		return Table[std::clamp(WorkerCount, 0, Last)];
	}
}
