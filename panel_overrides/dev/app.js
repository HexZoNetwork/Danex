(() => {
    const root = document.documentElement;
    const themeToggle = document.getElementById('themeToggle');
    const themeLabel = document.getElementById('themeLabel');
    const clock = document.getElementById('clock');
    const palette = document.getElementById('palette');
    const commandInput = document.getElementById('commandInput');
    const commandList = document.getElementById('commandList');
    const commandOpen = document.getElementById('commandOpen');
    const commandEmpty = document.getElementById('commandEmpty');
    const menuToggle = document.getElementById('menuToggle');
    const railClose = document.getElementById('railClose');
    const scrim = document.getElementById('scrim');

    const storedTheme = localStorage.getItem('danex-theme');
    if (storedTheme === 'light' || storedTheme === 'dark') {
        root.dataset.theme = storedTheme;
    }
    themeLabel.textContent = root.dataset.theme === 'light' ? 'Light' : 'Dark';

    const setTheme = (theme) => {
        root.dataset.theme = theme;
        localStorage.setItem('danex-theme', theme);
        themeLabel.textContent = theme === 'light' ? 'Light' : 'Dark';
    };

    themeToggle.addEventListener('click', () => {
        setTheme(root.dataset.theme === 'light' ? 'dark' : 'light');
    });

    const counters = Array.from(document.querySelectorAll('[data-count]'));
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    counters.forEach((counter) => {
        const target = Number(counter.dataset.count);
        const decimals = Number(counter.dataset.decimals || 0);
        const format = (value) => value.toFixed(decimals);

        if (reducedMotion || document.hidden) {
            counter.textContent = format(target);
            return;
        }

        counter.textContent = format(0);
        const start = performance.now();
        const duration = 1250;

        const step = (now) => {
            const progress = Math.min((now - start) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            counter.textContent = format(target * eased);
            if (progress < 1) {
                window.requestAnimationFrame(step);
            } else {
                counter.textContent = format(target);
            }
        };

        window.requestAnimationFrame(step);
    });

    const updateClock = () => {
        const now = new Date();
        clock.textContent = now.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    };
    updateClock();
    window.setInterval(updateClock, 1000);

    const navItems = Array.from(document.querySelectorAll('.nav-item'));
    navItems.forEach((item) => {
        item.addEventListener('click', (event) => {
            event.preventDefault();
            navItems.forEach((entry) => entry.classList.remove('is-active'));
            item.classList.add('is-active');
            document.body.classList.remove('nav-open');
            menuToggle.setAttribute('aria-expanded', 'false');
        });
    });

    const closeNav = () => {
        document.body.classList.remove('nav-open');
        menuToggle.setAttribute('aria-expanded', 'false');
    };

    menuToggle.addEventListener('click', () => {
        const open = document.body.classList.toggle('nav-open');
        menuToggle.setAttribute('aria-expanded', String(open));
    });
    scrim.addEventListener('click', closeNav);
    railClose.addEventListener('click', closeNav);

    let selectedIndex = 0;

    const visibleCommands = () =>
        Array.from(commandList.querySelectorAll('button')).filter((button) => !button.hidden);

    const highlight = (index) => {
        const items = visibleCommands();
        if (!items.length) return;
        selectedIndex = (index + items.length) % items.length;
        items.forEach((item, itemIndex) => item.classList.toggle('is-selected', itemIndex === selectedIndex));
        items[selectedIndex].scrollIntoView({ block: 'nearest' });
    };

    const openPalette = () => {
        palette.hidden = false;
        commandInput.value = '';
        commandEmpty.hidden = true;
        Array.from(commandList.querySelectorAll('button')).forEach((button) => {
            button.hidden = false;
        });
        highlight(0);
        window.setTimeout(() => commandInput.focus(), 30);
    };

    const closePalette = () => {
        palette.hidden = true;
        commandOpen.focus();
    };

    const flashTarget = (element) => {
        if (!element) return;
        element.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'center' });
        element.classList.add('is-highlight');
        window.setTimeout(() => element.classList.remove('is-highlight'), 1800);
    };

    const runCommand = (button) => {
        const label = button.dataset.command || button.textContent.trim();
        closePalette();

        if (label.startsWith('Open ')) {
            const name = label.slice(5).toLowerCase();
            const server = Array.from(document.querySelectorAll('.server')).find(
                (entry) => (entry.querySelector('.server-name')?.textContent || '').trim().toLowerCase() === name
            );

            if (server) {
                flashTarget(server);
                return;
            }
        }

        if (label === 'View audit log') {
            flashTarget(document.querySelector('.activity'));
            return;
        }

        if (label === 'Toggle appearance') {
            themeToggle.click();
            return;
        }

        const toast = document.createElement('div');
        toast.className = 'toast';
        toast.textContent = label;
        document.body.appendChild(toast);
        window.requestAnimationFrame(() => toast.classList.add('is-visible'));
        window.setTimeout(() => {
            toast.classList.remove('is-visible');
            window.setTimeout(() => toast.remove(), 300);
        }, 1800);
    };

    commandOpen.addEventListener('click', openPalette);
    palette.querySelector('[data-close]').addEventListener('click', closePalette);
    commandInput.addEventListener('input', () => {
        const query = commandInput.value.trim().toLowerCase();
        Array.from(commandList.querySelectorAll('button')).forEach((button) => {
            button.hidden = query !== '' && !button.textContent.toLowerCase().includes(query);
        });
        commandEmpty.hidden = visibleCommands().length > 0;
        highlight(0);
    });

    commandList.addEventListener('click', (event) => {
        const button = event.target.closest('button');
        if (button) runCommand(button);
    });

    document.addEventListener('keydown', (event) => {
        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
            event.preventDefault();
            palette.hidden ? openPalette() : closePalette();
            return;
        }
        if (event.key === 'Escape') {
            if (!palette.hidden) closePalette();
            closeNav();
            return;
        }
        if (palette.hidden) return;
        if (event.key === 'ArrowDown') {
            event.preventDefault();
            highlight(selectedIndex + 1);
        } else if (event.key === 'ArrowUp') {
            event.preventDefault();
            highlight(selectedIndex - 1);
        } else if (event.key === 'Enter') {
            const items = visibleCommands();
            if (items[selectedIndex]) {
                event.preventDefault();
                runCommand(items[selectedIndex]);
            }
        }
    });

    commandList.querySelectorAll('button').forEach((button) => {
        button.addEventListener('mouseenter', () => {
            const items = visibleCommands();
            highlight(items.indexOf(button));
        });
    });
})();
