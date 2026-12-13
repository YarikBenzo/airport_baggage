from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.config import ConfigError
from app.db import make_engine, make_sessions
from app.catalogs import by_code
from app.models import Role, User
from app.rules import ADMIN, RuleError, hash_password
from app.services import audit


def main():
    login = "admin"
    name = "Сушков Ярослав Сергеевич"

    try:
        engine = make_engine(owner=True)

        try:
            sessions = make_sessions(engine)

            with sessions.begin() as session:
                existing = session.scalar(
                    select(User).where(User.login == login)
                )

                if existing is not None:
                    print("Администратор с таким логином уже существует.")
                    return

                password = getpass("Введите пароль администратора: ")

                if password != getpass("Повторите пароль: "):
                    print("Пароли не совпадают.")
                    return

                user = User(
                    login=login,
                    name=name,
                    role_ref=by_code(session, Role, ADMIN),
                    password_hash=hash_password(password, login)
                )

                session.add(user)
                session.flush()

                audit(
                    session,
                    user,
                    "Создание администратора",
                    {"user_id": user.id}
                )

            print("Администратор успешно создан.")

        finally:
            engine.dispose()

    except (ConfigError, RuleError) as error:
        print(error)

    except  SQLAlchemyError as error:
        print(error)


if __name__ == "__main__":
    main()