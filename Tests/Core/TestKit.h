#pragma once

// Минимальный каркас автотестов без внешних зависимостей.

#include <cmath>
#include <cstdio>
#include <functional>
#include <string>
#include <vector>

namespace TestKit
{
	struct FCase
	{
		std::string Name;
		std::function<void()> Body;
	};

	inline std::vector<FCase>& Cases()
	{
		static std::vector<FCase> All;
		return All;
	}

	inline int& Failures()
	{
		static int Count = 0;
		return Count;
	}

	inline int& Checks()
	{
		static int Count = 0;
		return Count;
	}

	struct FRegister
	{
		FRegister(const char* Name, std::function<void()> Body) { Cases().push_back({ Name, std::move(Body) }); }
	};

	inline void Report(bool bOk, const char* Expression, const char* File, int Line, const std::string& Details)
	{
		++Checks();
		if (!bOk)
		{
			++Failures();
			std::printf("    FAIL %s:%d  %s  %s\n", File, Line, Expression, Details.c_str());
		}
	}
}

#define TEST_CASE(Name) \
	static void Name(); \
	static const TestKit::FRegister Name##Registration(#Name, &Name); \
	static void Name()

#define EXPECT(Expression) TestKit::Report((Expression), #Expression, __FILE__, __LINE__, "")

#define EXPECT_NEAR(Actual, Expected, Tolerance) \
	do { \
		const double ActualValue = static_cast<double>(Actual); \
		const double ExpectedValue = static_cast<double>(Expected); \
		TestKit::Report(std::abs(ActualValue - ExpectedValue) <= static_cast<double>(Tolerance), #Actual " ~ " #Expected, __FILE__, __LINE__, \
			"got " + std::to_string(ActualValue) + ", want " + std::to_string(ExpectedValue)); \
	} while (false)

#define EXPECT_MSG(Expression, Details) TestKit::Report((Expression), #Expression, __FILE__, __LINE__, (Details))
