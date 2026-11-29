document.querySelectorAll('[data-image-preview]').forEach((input) => {
    const preview = document.querySelector('[data-preview-target]');
    const placeholder = document.querySelector('[data-preview-placeholder]');
    let previewUrl;

    input.addEventListener('change', () => {
        if (previewUrl) {
            URL.revokeObjectURL(previewUrl);
            previewUrl = undefined;
        }

        const [file] = input.files;
        if (!file) {
            preview.hidden = true;
            placeholder.hidden = false;
            preview.removeAttribute('src');
            return;
        }

        previewUrl = URL.createObjectURL(file);
        preview.src = previewUrl;
        preview.hidden = false;
        placeholder.hidden = true;
    });
});

document.querySelectorAll('[data-phone-validation]').forEach((input) => {
    const updateValidityMessage = () => {
        input.setCustomValidity(input.validity.patternMismatch ? 'Enter a valid number.' : '');
    };

    input.addEventListener('input', updateValidityMessage);
    updateValidityMessage();
});
