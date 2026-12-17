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
    const box = btn.closest(ITEM_ROW).querySelector('.comment-box');
    const opening = box.style.display === 'none';
    box.style.display = opening ? 'block' : 'none';

    if (opening) fitHeight(box.querySelector('textarea'));
    else setEditing(box, false);   // always reopens as read-only
}

function toggleEdit(btn) {
    const box = btn.closest('.comment-box');
    const field = box.querySelector('textarea');
    setEditing(box, field.readOnly);
}

function setEditing(box, editing) {
    const field = box.querySelector('textarea');
    field.readOnly = !editing;
    box.querySelector('.comment-counter').hidden = !editing;
    box.querySelector('.comment-edit-btn').textContent = editing ? 'Save' : 'Edit';

    if (editing) {
        field.focus();
        field.setSelectionRange(field.value.length, field.value.length);   // cursor at the end
    } else {
        field.blur();   // closes the phone keyboard
    }
}

function fitHeight(field) {
    field.style.height = 'auto';
    field.style.height = (field.scrollHeight + 2) + 'px';   // +2 for the border
}

function onCommentInput(field) {
    fitHeight(field);
    field.closest('.comment-box').querySelector('.char-count').textContent = field.value.length;
    refreshCommentIcon(field);
}

function refreshCommentIcon(field) {
    const row = field.closest(ITEM_ROW);
    const hasText = field.value.trim() !== '';
    row.querySelector('.comment-btn').classList.toggle('has-comment', hasText);
}

document.addEventListener('input', function (e) {
    if (e.target.matches('.comment-box textarea')) refreshCommentIcon(e.target);
});