// Pause at each checkpoint so the macOS test can inspect both threads.
#define _WIN32_WINNT 0x0a00
#include <stdio.h>
#include <windows.h>

static DWORD WINAPI worker(void *ready) {
    if (FAILED(SetThreadDescription(GetCurrentThread(), L"SojuWorker"))) return 1;
    SetEvent(ready);
    Sleep(30000);
    return 0;
}

int main(void) {
    HANDLE main_thread = GetCurrentThread();
    HANDLE ready = CreateEventW(NULL, FALSE, FALSE, NULL);
    if (FAILED(SetThreadDescription(main_thread, L"SojuMain")) || !ready ||
        !CreateThread(NULL, 0, worker, ready, 0, NULL) ||
        WaitForSingleObject(ready, 5000) != WAIT_OBJECT_0) return 1;

    for (int step = 0; step < 3; ++step) {
        BOOL disabled;
        if (step && !SetThreadPriorityBoost(main_thread, step == 1)) return 2;
        if (!GetThreadPriorityBoost(main_thread, &disabled) || !!disabled != (step == 1) ||
            GetPriorityClass(GetCurrentProcess()) != NORMAL_PRIORITY_CLASS ||
            GetThreadPriority(main_thread) != THREAD_PRIORITY_NORMAL) return 3;
        puts("ready");
        fflush(stdout);
        if (getchar() != 'x') return 4;
    }
    return 0;
}
