const menuToggle = document.getElementById('menu-toggle');
    const sidebar = document.getElementById('sidebar');

    menuToggle.addEventListener('click', () => {
        sidebar.classList.toggle('active');
    });

    // Wait for the page to load
    setTimeout(function() {
        const flashes = document.querySelectorAll('.flash-message');
        flashes.forEach(function(flash) {
            flash.style.transition = "opacity 0.5s ease";
            flash.style.opacity = "0";
            setTimeout(() => flash.remove(), 500);
        });
    }, 4000); // 4000ms = 4 seconds

function toggleGroup(header) {
    header.closest('.group').classList.toggle('collapsed');
}

function toggleDropdown() {
    const panel = document.getElementById('categoryPanel');
    const isOpen = panel.style.display === 'block';
    panel.style.display = isOpen ? 'none' : 'block';
    document.querySelector('.custom-select').classList.toggle('open', !isOpen);
}

function selectOption(el) {
    document.querySelectorAll('.option.selected').forEach(o => o.classList.remove('selected'));
    el.classList.add('selected');
    document.getElementById('categoryId').value = el.dataset.value;
    document.querySelector('.select-trigger').textContent = el.textContent;
    document.querySelector('.custom-select').classList.remove('open');
    document.getElementById('categoryPanel').style.display = 'none';
}

document.querySelectorAll('textarea[data-counter]').forEach(function (field) {
    const counter = document.getElementById(field.dataset.counter);
    const update = function () {
        counter.textContent = field.value.length;
        counter.style.color = field.value.length >= field.maxLength * 0.9 ? '#ff8a8a' : '';
    };
    field.addEventListener('input', update);
    update();   // shows the right count when the field is pre-filled (e.g. on an edit page)
});

const ITEM_ROW = '.shopping-row';   // change to the real class of your row

function toggleComment(btn) {
    const row = btn.closest(ITEM_ROW);
    const box = row.querySelector('.comment-box');
    const opening = box.style.display === 'none';
    box.style.display = opening ? 'block' : 'none';
    if (opening) box.querySelector('textarea').focus();
}

function refreshCommentIcon(field) {
    const row = field.closest(ITEM_ROW);
    const hasText = field.value.trim() !== '';
    row.querySelector('.comment-btn').classList.toggle('has-comment', hasText);
}

document.addEventListener('input', function (e) {
    if (e.target.matches('.comment-box textarea')) refreshCommentIcon(e.target);
});