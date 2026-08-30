from redis import Redis
from rq import Queue, Worker

from app.config import settings

if __name__ == "__main__":
    conn = Redis.from_url(settings.REDIS_URL)
    queue = Queue(settings.RQ_QUEUE_NAME, connection=conn)
    worker = Worker([queue], connection=conn)
    worker.work()
