#pragma once

#include "WhiteoutCore/Api.h"

namespace Whiteout
{
	/** Что происходит с теплом в помещении прямо сейчас. */
	struct FRoomConditions
	{
		float OutsideC = -30.0f;
		float WindMs = 0.0f;
		float OpenDoorAreaM2 = 0.0f; // суммарная площадь открытых проёмов наружу
		float HeaterW = 0.0f;        // мощность работающего отопления
		float ThermostatC = 20.0f;   // выше этой температуры отопление не греет
	};

	/** Тепловой баланс помещения: отопление, утечка через стены и открытая дверь. */
	struct FRoom
	{
		float VolumeM3 = 60.0f;
		float WallLossWPerK = 55.0f; // утечка через стены на градус разницы

		float TempC = -10.0f;

		WHITEOUTCORE_API void Step(const FRoomConditions& Conditions, float DeltaSeconds, float TimeScale);

		/** Установившаяся температура при неизменных условиях. */
		WHITEOUTCORE_API float Equilibrium(const FRoomConditions& Conditions) const;
	};
}
