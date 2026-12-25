#include "WhiteoutCore/SnowTracks.h"

#include <algorithm>
#include <cmath>
#include <limits>

namespace Whiteout
{
	namespace
	{
		/** Скорость занесения, см/с. Главную роль играет позёмка: она засыпает ямку сбоку. */
		float FillRateCmPerSecond(float Snowfall, float Drift)
		{
			const float Snow = std::clamp(Snowfall, 0.0f, 1.0f);
			const float Blown = std::clamp(Drift, 0.0f, 1.0f);
			return 0.012f * Snow + 0.35f * Blown * Blown * Blown;
		}
	}

	bool FFootContact::Update(float HeightCm)
	{
		if (bPlanted)
		{
			if (HeightCm > LiftHeightCm)
			{
				bPlanted = false;
			}
			return false;
		}
		if (HeightCm <= TouchHeightCm)
		{
			bPlanted = true;
			return true;
		}
		return false;
	}

	FSnowTracks::FSnowTracks(int MaxTracks)
		: MaxCount(std::max(MaxTracks, 1))
	{
		Ring.reserve(static_cast<std::size_t>(MaxCount));
	}

	void FSnowTracks::Add(const FTrack& Track)
	{
		if (Track.DepthCm <= 0.0f)
		{
			return;
		}
		if (static_cast<int>(Ring.size()) >= MaxCount)
		{
			Ring.erase(Ring.begin()); // самый старый
		}
		Ring.push_back(Track);
		bDirty = true;
	}

	bool FSnowTracks::Advance(float DeltaSeconds, float Snowfall, float Drift)
	{
		const float FillCm = FillRateCmPerSecond(Snowfall, Drift) * std::max(DeltaSeconds, 0.0f);
		if (!Ring.empty() && FillCm > 0.0f)
		{
			for (FTrack& Track : Ring)
			{
				Track.Fill += FillCm / Track.DepthCm;
			}
			const std::size_t Before = Ring.size();
			Ring.erase(std::remove_if(Ring.begin(), Ring.end(), [](const FTrack& Track) { return Track.Fill >= 1.0f; }), Ring.end());

			// Перерисовываем, когда заметно изменилась глубина, а не каждый кадр.
			UndrawnFill += FillCm;
			bDirty = bDirty || Ring.size() != Before || UndrawnFill > 0.25f;
		}
		const bool bRedraw = bDirty;
		if (bRedraw)
		{
			bDirty = false;
			UndrawnFill = 0.0f;
		}
		return bRedraw;
	}

	float FSnowTracks::LifetimeSeconds(float DepthCm, float Snowfall, float Drift)
	{
		const float Rate = FillRateCmPerSecond(Snowfall, Drift);
		return Rate > 0.0f ? DepthCm / Rate : std::numeric_limits<float>::infinity();
	}
}
