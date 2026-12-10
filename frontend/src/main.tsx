import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

function App() {
    // Определение начальной страницы по адресу браузера
    const [page, setPage] = useState(
        location.pathname === '/register' ? 'register' : 'login'
    );

    // Данные для регистрации и входа
    const [login, setLogin] = useState('');
    const [password, setPassword] = useState('');

    // JWT и имя авторизованного пользователя
    const [token, setToken] = useState('');
    const [who, setWho] = useState('');

    // Идентификатор, название и содержимое ресурса
    const [rid, setRid] = useState('');
    const [title, setTitle] = useState('Документ DAC');
    const [content, setContent] = useState('Учебный ресурс');

    // Получатель и назначаемые права доступа
    const [target, setTarget] = useState('reader');
    const [read, setRead] = useState(true);
    const [update, setUpdate] = useState(false);
    const [del, setDel] = useState(false);

    // HTTP-статус и содержимое ответа сервера
    const [status, setStatus] = useState<number | null>(null);
    const [result, setResult] = useState('Выполните действие');

    // Переход между страницами без перезагрузки браузера
    function navigate(p: string) {
        setPage(p);
        history.pushState({}, '', `/${p}`);
        setStatus(null);
        setResult('Выполните действие');
    }

    // Отправка HTTP-запросов к серверной части
    async function request(
        method: string,
        path: string,
        body?: object
    ) {
        try {
            const response = await fetch('/api' + path, {
                method,
                headers: {
                    'Content-Type': 'application/json',

                    // Добавление JWT при наличии авторизации
                    ...(token
                        ? { Authorization: `Bearer ${token}` }
                        : {})
                },

                // Преобразование тела запроса в JSON
                ...(body
                    ? { body: JSON.stringify(body) }
                    : {})
            });

            // Получение ответа сервера
            const data = await response.json();
            setStatus(response.status);

            // JWT не отображается в панели результатов
            setResult(
                JSON.stringify(
                    data.access_token
                        ? {
                            message: 'Вход выполнен',
                            login: data.login
                        }
                        : data,
                    null,
                    2
                )
            );

            // Возвращение данных при успешном запросе
            return response.ok ? data : null;
        } catch {
            // Обработка ошибки подключения к серверу
            setStatus(null);
            setResult('Не удалось связаться с сервером');
            return null;
        }
    }

    // Обработка формы регистрации или входа
    async function credentials(e: React.FormEvent) {
        e.preventDefault();

        const mode = page;

        const data = await request('POST', `/${mode}`, {
            login,
            password
        });

        // Очистка поля пароля после выполнения запроса
        setPassword('');

        // Сохранение JWT после успешного входа
        if (data && mode === 'login') {
            setToken(data.access_token);
            setWho(data.login);
            setPage('resources');
            history.pushState({}, '', '/resources');
        }
    }

    // Формирование адреса конкретного ресурса
    function resourcePath() {
        return '/resources/' + encodeURIComponent(rid);
    }

    // Создание нового ресурса
    async function create() {
        const data = await request('POST', '/resources', {
            title,
            content
        });

        // Сохранение идентификатора созданного ресурса
        if (data) {
            setRid(String(data.id));
        }
    }

    // Формирование пользовательского интерфейса
    return (
        <main>
            <header>
                <div>
                    <small>ПАСЗИ / ЛАБОРАТОРНАЯ РАБОТА 4</small>
                    <h1>Дискреционная модель доступа</h1>
                </div>
                <span className="identity">
                    {who ? `Пользователь: ${who}` : 'Гость'}
                </span>
            </header>

            <nav>
                <button onClick={() => navigate('register')}>
                    Регистрация
                </button>
                <button onClick={() => navigate('login')}>
                    Вход
                </button>

                {token && (
                    <>
                        <button onClick={() => navigate('resources')}>
                            Ресурсы
                        </button>
                        <button onClick={() => {
                            setToken('');
                            setWho('');
                            navigate('login');
                        }}>
                            Выйти
                        </button>
                    </>
                )}
            </nav>

            {page === 'resources' && token ? (
                <div className="columns">
                    <section>
                        <h2>Ресурс</h2>

                        <label>
                            ID ресурса
                            <input
                                value={rid}
                                onChange={e => setRid(e.target.value)}
                                placeholder="ID после создания"
                            />
                        </label>

                        <label>
                            Название
                            <input
                                value={title}
                                onChange={e => setTitle(e.target.value)}
                            />
                        </label>

                        <label>
                            Содержимое
                            <textarea
                                value={content}
                                onChange={e => setContent(e.target.value)}
                            />
                        </label>

                        <div className="buttons">
                            <button onClick={create}>
                                Создать
                            </button>

                            <button
                                disabled={!rid}
                                onClick={() =>
                                    request('GET', resourcePath())
                                }
                            >
                                Читать
                            </button>

                            <button
                                disabled={!rid}
                                onClick={() =>
                                    request('PUT', resourcePath(), {
                                        title,
                                        content
                                    })
                                }
                            >
                                Изменить
                            </button>

                            <button
                                className="danger"
                                disabled={!rid}
                                onClick={() =>
                                    request('DELETE', resourcePath())
                                }
                            >
                                Удалить
                            </button>
                        </div>

                        <p>
                            Разрешения проверяет backend,
                            даже если кнопки доступны.
                        </p>
                    </section>

                    <section>
                        <h2>Выдача прав владельцем</h2>

                        <label>
                            Логин получателя
                            <input
                                value={target}
                                onChange={e => setTarget(e.target.value)}
                            />
                        </label>

                        <label className="check">
                            <input
                                type="checkbox"
                                checked={read}
                                onChange={e => setRead(e.target.checked)}
                            />
                            Чтение (can_read)
                        </label>

                        <label className="check">
                            <input
                                type="checkbox"
                                checked={update}
                                onChange={e => setUpdate(e.target.checked)}
                            />
                            Изменение (can_update)
                        </label>

                        <label className="check">
                            <input
                                type="checkbox"
                                checked={del}
                                onChange={e => setDel(e.target.checked)}
                            />
                            Удаление (can_delete)
                        </label>

                        <button
                            disabled={!rid}
                            onClick={() =>
                                request(
                                    'PUT',
                                    resourcePath() + '/permissions',
                                    {
                                        login: target,
                                        can_read: read,
                                        can_update: update,
                                        can_delete: del
                                    }
                                )
                            }
                        >
                            Сохранить права
                        </button>

                        <p>
                            Используется текущий ID ресурса.
                            Права заменяются выбранным набором.
                        </p>
                    </section>
                </div>
            ) : (
                <section className="auth">
                    <h2>
                        {page === 'register' ? 'Регистрация' : 'Вход'}
                    </h2>

                    <form onSubmit={credentials}>
                        <label>
                            Логин
                            <input
                                value={login}
                                onChange={e => setLogin(e.target.value)}
                                autoComplete="username"
                            />
                        </label>

                        <label>
                            Пароль
                            <input
                                type="password"
                                value={password}
                                onChange={e => setPassword(e.target.value)}
                                autoComplete={
                                    page === 'register'
                                        ? 'new-password'
                                        : 'current-password'
                                }
                            />
                        </label>

                        <button type="submit">
                            {page === 'register'
                                ? 'Зарегистрироваться'
                                : 'Войти'}
                        </button>
                    </form>
                </section>
            )}

            <section className="output">
                <h2>
                    Ответ backend
                    {status !== null && (
                        <span className={status < 400 ? 'ok' : 'err'}>
                            HTTP {status}
                        </span>
                    )}
                </h2>
                <pre>{result}</pre>
            </section>
        </main>
    );
}

// Подключение React-приложения к элементу root
createRoot(document.getElementById('root')!).render(<App />);
