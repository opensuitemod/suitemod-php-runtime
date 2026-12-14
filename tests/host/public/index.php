<?php

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $file = $_FILES['file'] ?? null;
    if ($file === null || $file['error'] !== UPLOAD_ERR_OK) {
        http_response_code(422);
        echo 'Upload error ', $file['error'] ?? 'missing';
        exit;
    }

    echo filesize($file['tmp_name']);
    exit;
}

echo getenv('APP_URL'), $_SERVER['REQUEST_URI'], ' https=', $_SERVER['HTTPS'] ?? 'off';
