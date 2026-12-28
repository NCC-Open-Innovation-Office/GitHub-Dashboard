import asyncio
import unittest

from backend.app.services.request_queue import Priority, RequestQueue


class RequestQueueTests(unittest.IsolatedAsyncioTestCase):
    async def test_processes_queued_requests_by_priority(self):
        queue = RequestQueue()
        calls = []

        async def operation(value):
            calls.append(value)
            return value.upper()

        low = asyncio.create_task(queue.add_request(Priority.LOW, operation, "low"))
        high = asyncio.create_task(queue.add_request(Priority.HIGH, operation, "high"))
        await asyncio.sleep(0)
        queue.start()
        try:
            results = await asyncio.wait_for(asyncio.gather(low, high), timeout=2)
            self.assertEqual(results, ["LOW", "HIGH"])
            self.assertEqual(calls, ["high", "low"])
        finally:
            await queue.stop()

    async def test_propagates_errors_and_continues_processing(self):
        queue = RequestQueue()

        async def fail():
            raise RuntimeError("request failed")

        async def succeed():
            return "ok"

        failed = asyncio.create_task(queue.add_request(Priority.HIGH, fail))
        succeeded = asyncio.create_task(queue.add_request(Priority.HIGH, succeed))
        queue.start()
        try:
            results = await asyncio.wait_for(
                asyncio.gather(failed, succeeded, return_exceptions=True), timeout=2
            )
            self.assertIsInstance(results[0], RuntimeError)
            self.assertEqual(str(results[0]), "request failed")
            self.assertEqual(results[1], "ok")
        finally:
            await queue.stop()


if __name__ == "__main__":
    unittest.main()
