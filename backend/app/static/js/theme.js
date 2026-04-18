(function () {
    const storageKey = 'legalmind-theme';

    function getPreferredTheme() {
        const saved = window.localStorage.getItem(storageKey);
        if (saved === 'light' || saved === 'dark') {
            return saved;
        }
        return 'dark';
    }

    function applyTheme(theme) {
        document.documentElement.setAttribute('data-theme', theme);
        document.documentElement.style.colorScheme = theme;
        const toggles = document.querySelectorAll('[data-theme-toggle]');

        toggles.forEach((toggle) => {
            const isLight = theme === 'light';
            toggle.setAttribute('aria-pressed', String(isLight));
            toggle.setAttribute('aria-label', isLight ? 'Switch to dark mode' : 'Switch to light mode');

            const label = toggle.querySelector('[data-theme-label]');
            const icon = toggle.querySelector('[data-theme-icon]');
            if (label) {
                label.textContent = isLight ? 'Dark Mode' : 'Light Mode';
            }
            if (icon) {
                icon.textContent = isLight ? '🌙' : '☀';
            }
        });
    }

    function toggleTheme() {
        const nextTheme = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
        window.localStorage.setItem(storageKey, nextTheme);
        applyTheme(nextTheme);
    }

    document.addEventListener('DOMContentLoaded', function () {
        applyTheme(getPreferredTheme());
        document.querySelectorAll('[data-theme-toggle]').forEach((toggle) => {
            toggle.addEventListener('click', toggleTheme);
        });
    });
})();
