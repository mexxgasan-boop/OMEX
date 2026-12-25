#include "TestKit.h"

#include <cstring>

int main(int ArgCount, char** Args)
{
	const char* Filter = ArgCount > 1 ? Args[1] : "";
	int Run = 0;
	int FailedCases = 0;
	for (const TestKit::FCase& Case : TestKit::Cases())
	{
		if (std::strstr(Case.Name.c_str(), Filter) == nullptr)
		{
			continue;
		}
		const int Before = TestKit::Failures();
		Case.Body();
		const bool bPassed = TestKit::Failures() == Before;
		FailedCases += bPassed ? 0 : 1;
		++Run;
		std::printf("  %s  %s\n", bPassed ? "ok  " : "FAIL", Case.Name.c_str());
	}
	std::printf("\n%d tests, %d failed, %d checks\n", Run, FailedCases, TestKit::Checks());
	return (FailedCases == 0 && Run > 0) ? 0 : 1;
}
