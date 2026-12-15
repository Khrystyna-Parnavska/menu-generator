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