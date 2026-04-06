sudo apt-get install postgresql postgresql-contrib

Войдите в PostgreSQL
sudo -u postgres psql

Создайте БД
CREATE DATABASE bikesharing;

Выйдите
\q

Установите зависимости:
pip install -r requirements.txt

Настройте подключение в файле .env

Запустите приложение:
uvicorn API:app --reload --host 0.0.0.0 --port 8000