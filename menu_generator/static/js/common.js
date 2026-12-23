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

try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    document.cookie = "tz=" + encodeURIComponent(tz) + "; path=/; max-age=31536000; SameSite=Lax";
  } catch (e) {}

function addIngredient() {
    const container = document.getElementById('ingredient-list');
    const newRow = document.createElement('div');
    newRow.className = 'ingredient-row';
    newRow.style = "display: flex; gap: 10px; margin-bottom: 15px; align-items: stretch; justify-content: flex-start; flex-wrap: wrap; padding: 10px; \
                        background: var(--ing-row-bg); width: 100%; border-radius: 8px; box-sizing: border-box;";

    // We use backticks (`) for the template to include the new logic
    newRow.innerHTML = `
        <div style="flex: 2; min-width: 200px; display: flex; flex-direction: column; position: relative;">
            <input type="text" name="ing_name[]" list="existing-ingredients" 
                   placeholder=" Search or type ingredient..." 
                   class="custom-input name-input" style="width: 100%;" 
                   oninput="validateIngredient(this)" required>
            
            <button type="button" class="add-to-db-btn" onclick="openIngredientModal(this)" 
                    style="display:none; position:absolute; right:8px; top:7px; 
                           background:var(--text-pink); color:white; border:none; 
                           border-radius: 50px; font-size: 11px; font-weight: bold; 
                           padding: 6px 14px; cursor:pointer; z-index: 10;">
                + Add to DB
            </button>
            <small class="new-ing-warning" style="display: none; color: #ff4d4d; font-size: 0.8em; margin-top: 5px; text-align: center;">⚠️ New ingredient</small>
        </div>

        <div style="display: flex; gap: 10px; flex: 1; min-width: 150px;">
            <input type="number" step="0.01" min="0" max="9999.99" name="ing_measure[]" placeholder="Amt" class="custom-input" style="flex: 1;">
            <select name="ing_unit[]" class="custom-input" style="flex: 1;" required>
                ${unitOptions}
            </select>
        </div>

        <div style="display: flex; gap: 10px; flex: 1; min-width: 150px;">
            <input type="text" name="ing_prep_notes[]" placeholder="Slicing/Preparation Notes" class="custom-input" style="flex: 1.5; min-width: 100px;">

            <button type="button" onclick="deleteIngredient(this)" class="action-btn" 
                    style="flex: 0 0 44px; background: #ff4d4d; border: none; cursor: pointer; 
                           display: flex; align-items: center; justify-content: center; 
                           height: 44px; width: 44px; border-radius: 8px; margin: 0;">
                ✕
            </button>
        </div>
    `;
    container.appendChild(newRow);
}

function validateIngredient(inputElement) {
    clearTimeout(typingTimer);
    const name = inputElement.value.trim(); // Fixed: .trim() instead of .strip()
    const row = inputElement.closest('.ingredient-row');
    const addBtn = row.querySelector('.add-to-db-btn');
    const warningText = row.querySelector('.new-ing-warning');

    if (name.length < 2) {
        addBtn.style.display = 'none';
        warningText.style.display = 'none';
        inputElement.style.borderColor = "";
        return;
    }

    typingTimer = setTimeout(async () => {
        // We check against your existing datalist first for speed
        const list = document.getElementById('existing-ingredients');
        const options = Array.from(list.options).map(opt => opt.value.toLowerCase());
        
        if (options.includes(name.toLowerCase())) {
            // MATCH FOUND
            addBtn.style.display = 'none';
            warningText.style.display = 'none';
            inputElement.style.borderColor = "#4CAF50"; // Green
        } else {
            // NEW INGREDIENT
            addBtn.style.display = 'block'; // SHOW THE BUTTON
            warningText.style.display = 'block';
            inputElement.style.borderColor = "#ff9800"; // Orange
        }
    }, 400); // Check after 400ms of no typing
}

function openIngredientModal(btn) {
    const container = btn.parentElement;
    const nameInput = container.querySelector('.name-input'); // This was returning null
    
    if (!nameInput) {
        console.error("Could not find .name-input. Did you add the class to the input?");
        return;
    }
    
    const name = nameInput.value;
    currentRowForNewIngredient = container.closest('.ingredient-row');
    
    document.getElementById('new_ing_name').value = name;
    document.getElementById('ingredientModal').style.display = 'flex';
}

function closeModal() {
    document.getElementById('ingredientModal').style.display = 'none';
    currentRowForNewIngredient = null;
} 

async function saveNewIngredient() {
    const name = document.getElementById('new_ing_name').value;
    const density = document.getElementById('new_ing_density').value;
    const description = document.getElementById('new_ing_description').value;
    const categoryId = document.getElementById('categoryId').value;


    // Validation
    if (!name) {
        alert("Name is missing!");
        return;
    }
    if (!categoryId) {
        alert("Please select a category.");
        return;
    }

    // 2. Send the data to your Flask API
    const response = await fetch('/api/add-ingredient', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
            name: name, 
            density: density,
            description: description || "", // Default to empty string if empty
            category_id: categoryId 
        })
    });

    if (response.ok) {
        // 3. Update the global datalist so it's recognized as "Existing" immediately
        const datalist = document.getElementById('existing-ingredients');
        if (datalist) {
            const option = document.createElement('option');
            option.value = name;
            datalist.appendChild(option);
        }

        // 4. Update the specific row that triggered the modal
        if (currentRowForNewIngredient) {
            const addBtn = currentRowForNewIngredient.querySelector('.add-to-db-btn');
            const warning = currentRowForNewIngredient.querySelector('.new-ing-warning');
            const nameInput = currentRowForNewIngredient.querySelector('.name-input');

            if (addBtn) addBtn.style.display = 'none';
            if (warning) warning.style.display = 'none';
            if (nameInput) nameInput.style.borderColor = "#4CAF50"; // Turn Green
        }

        // 5. Reset modal for next time
        document.getElementById('categoryId').value = '';
        document.getElementById('new_ing_density').value = '';
        document.getElementById('new_ing_description').value = '';
        closeModal();
    } else {
        const errorData = await response.json();
        alert("Error: " + (errorData.error || "Could not save ingredient"));
    }
}

function showDatalist(input) {
    // This trick clears the value briefly and restores it, 
    // which forces most browsers to drop the list down immediately.
    const val = input.value;
    input.value = '';
    input.value = val;
}

function deleteIngredient(button) {
    const container = document.getElementById('ingredient-list');
    // Prevents deleting the very last row
    if (container.getElementsByClassName('ingredient-row').length > 1) {
        button.parentElement.parentElement.remove();
    }

}