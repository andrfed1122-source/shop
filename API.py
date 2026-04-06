from fastapi import FastAPI, HTTPException, Request, Form, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import uuid
from jinja2 import Environment, FileSystemLoader, ChoiceLoader
from database import db
from config import Config
import logging

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Велошеринг API")


# Подключение к БД при старте приложения
@app.on_event("startup")
async def startup_event():
    """Инициализация подключения к БД при запуске"""
    try:
        db.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            database=Config.DB_NAME,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD
        )
        # Инициализация тестовых данных
        init_data()

        # Запускаем фоновую задачу для закрытия просроченных заказов
        import asyncio
        asyncio.create_task(close_expired_orders_periodically())

        logger.info("Приложение успешно запущено с подключением к PostgreSQL")
    except Exception as e:
        logger.error(f"Ошибка при запуске приложения: {e}")
        raise


@app.on_event("shutdown")
async def shutdown_event():
    """Закрытие соединения с БД при остановке"""
    if db.connection_pool:
        db.connection_pool.closeall()
        logger.info("Соединение с БД закрыто")


# Настройка шаблонов
templates = Jinja2Templates(directory="templates")
templates.env = Environment(
    loader=ChoiceLoader([FileSystemLoader("templates")]),
    auto_reload=True,
    cache_size=0
)


# Модели данных для API
class Shop(BaseModel):
    id: int
    name: str
    address: str
    phone: str


class RentalTransport(BaseModel):
    id: str
    shop_id: int
    name: str
    brand: str
    type: str
    price_per_hour: float
    is_available: bool
    description: str
    image_url: Optional[str] = None


class RentalOrder(BaseModel):
    order_id: str
    transport_id: str
    shop_id: int
    hours: int
    total_price: float
    start_time: datetime
    end_time: datetime
    customer_name: str
    customer_phone: str
    status: str = "active"


class CreateOrderRequest(BaseModel):
    hours: int
    customer_name: str
    customer_phone: str


# Инициализация тестовых данных
def init_data():
    """Инициализация тестовых данных в БД"""
    # Магазины
    shops_data = [
        {"id": 1, "name": "Велосипеды на Парковой",
         "address": "ул. Парковая, 15", "phone": "+7 (495) 123-45-67"},
        {"id": 2, "name": "BikePoint Центральный",
         "address": "пр. Ленина, 88", "phone": "+7 (495) 987-65-43"}
    ]
    db.init_shops(shops_data)

    # Транспорт
    transports_data = [
        {
            "id": "bike_1", "shop_id": 1, "name": "Stels Navigator 700",
            "brand": "Stels", "type": "горный", "price_per_hour": 200,
            "is_available": True,
            "description": "Отличный горный велосипед с амортизационной вилкой и 21 скоростью",
            "image_url": None
        },
        {
            "id": "bike_2", "shop_id": 1, "name": "Merida Crossway 100",
            "brand": "Merida", "type": "городской", "price_per_hour": 250,
            "is_available": True,
            "description": "Комфортный городской велосипед с удобным сиденьем и корзиной",
            "image_url": None
        },
        {
            "id": "bike_3", "shop_id": 2, "name": "Trek Domane AL 2",
            "brand": "Trek", "type": "шоссейный", "price_per_hour": 350,
            "is_available": True,
            "description": "Легкий шоссейный велосипед для быстрой езды по асфальту",
            "image_url": None
        },
        {
            "id": "bike_4", "shop_id": 2, "name": "Cube Kathmandu",
            "brand": "Cube", "type": "электро", "price_per_hour": 500,
            "is_available": False,
            "description": "Электровелосипед с увеличенным запасом хода",
            "image_url": None
        }
    ]

    for transport in transports_data:
        db.add_transport(transport)


async def close_expired_orders_periodically():
    """Фоновая задача для закрытия просроченных заказов каждую минуту"""
    while True:
        try:
            await asyncio.sleep(60)  # Проверяем каждую минуту
            db.close_orders()
            logger.info("Проверка просроченных заказов выполнена")
        except Exception as e:
            logger.error(f"Ошибка при закрытии просроченных заказов: {e}")


# Вспомогательные функции
def get_transport_by_shop(shop_id: int, transport_id: str) -> Optional[Dict]:
    """Получение транспорта с проверкой принадлежности магазину"""
    transport = db.get_transport(transport_id)
    if transport and transport['shop_id'] == shop_id:
        return transport
    return None


# Web endpoints
@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Перенаправление на список магазинов"""
    return await shops_list(request)


@app.get("/shop", response_class=HTMLResponse)
async def shops_list(request: Request):
    """Список всех магазинов"""
    shops = db.get_all_shops()
    return templates.TemplateResponse(
        name="shops.html",
        context={"request":request,"shops": shops}
    )


@app.get("/shop/{shop_id}", response_class=HTMLResponse)
async def shop_detail(request: Request, shop_id: int):
    """Детальная страница магазина со списком велосипедов"""
    shop = db.get_shop(shop_id)
    if not shop:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    transports = db.get_transports_by_shop(shop_id)

    return templates.TemplateResponse(
        name="shop_detail.html",
        context={"request": request,"shop": shop, "transports": transports}
    )


@app.get("/shop/{shop_id}/{transport_id}", response_class=HTMLResponse)
async def transport_detail(request: Request, shop_id: int, transport_id: str):
    """Детальная страница велосипеда с формой аренды"""
    shop = db.get_shop(shop_id)
    if not shop:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    transport = get_transport_by_shop(shop_id, transport_id)
    if not transport:
        raise HTTPException(status_code=404, detail="Велосипед не найден в этом магазине")

    return templates.TemplateResponse(
        name="transport_detail.html",
        context={
            "request": request,
            "shop": shop,
            "transport": transport
        }
    )


@app.post("/rent/{shop_id}/{transport_id}")
async def rent_transport(
        shop_id: int,
        transport_id: str,
        hours: int = Form(...),
        customer_name: str = Form(...),
        customer_phone: str = Form(...)
):
    """Обработка аренды велосипеда"""
    try:
        # Проверка существования магазина
        shop = db.get_shop(shop_id)
        if not shop:
            raise HTTPException(status_code=404, detail="Магазин не найден")

        # Проверка существования велосипеда
        transport = get_transport_by_shop(shop_id, transport_id)
        if not transport:
            raise HTTPException(status_code=404, detail="Велосипед не найден")

        # Проверка доступности
        if not transport['is_available']:
            raise HTTPException(status_code=400, detail="Велосипед временно недоступен для аренды")

        # Валидация часов
        if hours < 1 or hours > 24:
            raise HTTPException(status_code=400, detail="Аренда возможна от 1 до 24 часов")

        # Расчет стоимости
        total_price = transport['price_per_hour'] * hours

        # Создание заказа
        order_id = str(uuid.uuid4())[:8]
        start_time = datetime.now()
        end_time = start_time + timedelta(hours=hours)

        order_data = {
            "order_id": order_id,
            "transport_id": transport_id,
            "shop_id": shop_id,
            "hours": hours,
            "total_price": total_price,
            "start_time": start_time,
            "end_time": end_time,
            "customer_name": customer_name,
            "customer_phone": customer_phone
        }

        # Сохраняем заказ в БД
        db.create_order(order_data)

        # Обновляем доступность транспорта
        db.update_transport_availability(transport_id, False)

        return {
            "status": "success",
            "order_id": order_id,
            "message": f"Велосипед '{transport['name']}' арендован на {hours} час(ов)",
            "total_price": total_price,
            "end_time": end_time.isoformat()
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Ошибка при создании заказа: {e}")
        raise HTTPException(status_code=500, detail=f"Внутренняя ошибка сервера: {str(e)}")


# API endpoints
@app.get("/api/shops", response_model=List[Shop])
async def api_shops_list():
    """API endpoint для получения списка магазинов"""
    shops = db.get_all_shops()
    return shops


@app.get("/api/shop/{shop_id}/transports", response_model=List[RentalTransport])
async def api_shop_transports(shop_id: int):
    """API endpoint для получения велосипедов магазина"""
    shop = db.get_shop(shop_id)
    if not shop:
        raise HTTPException(status_code=404, detail="Магазин не найден")
    return db.get_transports_by_shop(shop_id)


@app.get("/api/transport/{transport_id}", response_model=RentalTransport)
async def api_transport_detail(transport_id: str):
    """API endpoint для получения деталей велосипеда"""
    transport = db.get_transport(transport_id)
    if not transport:
        raise HTTPException(status_code=404, detail="Велосипед не найден")
    return transport


@app.post("/api/shop/{shop_id}/transport/{transport_id}/rent", response_model=Dict)
async def api_rent_transport(
        shop_id: int,
        transport_id: str,
        order: CreateOrderRequest
):
    """API endpoint для аренды велосипеда"""
    # Аналогичная логика как в web endpoint, но с JSON ответом
    shop = db.get_shop(shop_id)
    if not shop:
        raise HTTPException(status_code=404, detail="Магазин не найден")

    transport = get_transport_by_shop(shop_id, transport_id)
    if not transport:
        raise HTTPException(status_code=404, detail="Велосипед не найден")

    if not transport['is_available']:
        raise HTTPException(status_code=400, detail="Велосипед недоступен")

    if order.hours < 1 or order.hours > 24:
        raise HTTPException(status_code=400, detail="Аренда возможна от 1 до 24 часов")

    total_price = transport['price_per_hour'] * order.hours
    order_id = str(uuid.uuid4())[:8]
    start_time = datetime.now()
    end_time = start_time + timedelta(hours=order.hours)

    order_data = {
        "order_id": order_id,
        "transport_id": transport_id,
        "shop_id": shop_id,
        "hours": order.hours,
        "total_price": total_price,
        "start_time": start_time,
        "end_time": end_time,
        "customer_name": order.customer_name,
        "customer_phone": order.customer_phone
    }

    db.create_order(order_data)
    db.update_transport_availability(transport_id, False)

    return {
        "status": "success",
        "order_id": order_id,
        "total_price": total_price,
        "end_time": end_time.isoformat()
    }


@app.get("/api/order/{order_id}")
async def api_get_order(order_id: str):
    """API endpoint для получения информации о заказе"""
    order = db.get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден")
    return order


@app.get("/api/stats")
async def api_stats():
    """API endpoint для получения статистики"""
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) as total_orders FROM rental_orders")
            total_orders = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) as active_orders FROM rental_orders WHERE status = 'active'")
            active_orders = cur.fetchone()[0]

            cur.execute("SELECT SUM(total_price) as total_revenue FROM rental_orders WHERE status = 'completed'")
            total_revenue = cur.fetchone()[0] or 0

            cur.execute("SELECT COUNT(*) as available_transports FROM rental_transport WHERE is_available = TRUE")
            available_transports = cur.fetchone()[0]

    return {
        "total_orders": total_orders,
        "active_orders": active_orders,
        "total_revenue": float(total_revenue),
        "available_transports": available_transports
    }


# Статические файлы
from fastapi.staticfiles import StaticFiles
import os
import asyncio

static_dir = "static"
if not os.path.exists(static_dir):
    os.makedirs(static_dir)

app.mount("/static", StaticFiles(directory="static"), name="static")