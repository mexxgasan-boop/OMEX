#pragma once

#include "WhiteoutCore/Api.h"

#include <vector>

namespace Whiteout
{
	/**
	 * Определяет момент, когда стопа встала на поверхность, по высоте её кости.
	 * След и звук шага появляются от реального касания, а не по таймеру.
	 */
	class FFootContact
	{
	public:
		/** HeightCm — высота подошвы над поверхностью. True — ровно в момент нового касания. */
		WHITEOUTCORE_API bool Update(float HeightCm);

		/** Персонаж в воздухе, телепортирован или только появился: следующее касание — новое. */
		void Lift() { bPlanted = false; }

		bool IsPlanted() const { return bPlanted; }

	private:
		// Разные пороги отрыва и касания гасят дрожание анимации у самой земли.
		static constexpr float TouchHeightCm = 2.5f;
		static constexpr float LiftHeightCm = 6.0f;

		bool bPlanted = false;
	};

	struct FTrack
	{
		double X = 0.0;
		double Y = 0.0;
		float YawDeg = 0.0f;
		float DepthCm = 0.0f; // исходная глубина
		float Fill = 0.0f;    // 0 — свежий, 1 — занесён полностью
		bool bLeft = false;
	};

	/**
	 * Следы вокруг наблюдателя. Каждый клиент ведёт их сам по видимым персонажам,
	 * по сети не передаётся ничего.
	 */
	class FSnowTracks
	{
	public:
		WHITEOUTCORE_API explicit FSnowTracks(int MaxTracks);

		WHITEOUTCORE_API void Add(const FTrack& Track);

		/** Заносит следы снегом. Возвращает true, если картинку пора перерисовать. */
		WHITEOUTCORE_API bool Advance(float DeltaSeconds, float Snowfall, float Drift);

		/** Сколько секунд след такой глубины проживёт при постоянной погоде. */
		WHITEOUTCORE_API static float LifetimeSeconds(float DepthCm, float Snowfall, float Drift);

		const std::vector<FTrack>& Tracks() const { return Ring; }

	private:
		std::vector<FTrack> Ring;
		int MaxCount = 0;
		bool bDirty = false;
		float UndrawnFill = 0.0f;
	};
}
